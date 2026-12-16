import uuid
from types import SimpleNamespace
from typing import cast
from unittest.mock import AsyncMock

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from langgraph.types import Interrupt as LangGraphInterrupt

from app.agents.concierge import studio
from app.agents.concierge.planner_adapter import BudgetDecision
from app.llm_langchain.errors import LangChainNotConfiguredError


@pytest.mark.anyio
async def test_studio_graph_builds_concierge_context_and_closes_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat_model = SimpleNamespace()
    chat_runtime = SimpleNamespace(
        provider="deepseek",
        model=chat_model,
        max_output_tokens=8192,
        aclose=AsyncMock(),
    )
    graph_result = {
        "messages": [
            HumanMessage(content="推荐九州"),
        ]
    }
    production_graph = SimpleNamespace(
        aget_state=AsyncMock(
            return_value=SimpleNamespace(
                values={},
                interrupts=(),
            )
        ),
        ainvoke=AsyncMock(return_value=graph_result),
    )

    async def fake_create_chat_runtime() -> SimpleNamespace:
        return chat_runtime

    monkeypatch.setattr(studio, "create_chat_runtime", fake_create_chat_runtime)
    monkeypatch.setattr(
        studio,
        "build_concierge_graph",
        lambda **_kwargs: production_graph,
    )

    result = await studio.build_studio_graph().ainvoke(
        {
            "messages": [
                HumanMessage(content="推荐九州"),
            ]
        },
        config={
            "configurable": {
                "thread_id": str(uuid.uuid4()),
            }
        },
    )

    assert result["messages"] == graph_result["messages"]
    context = production_graph.ainvoke.await_args.kwargs["context"]
    assert context.chat_model is chat_model
    assert context.user_id == uuid.UUID(int=0)
    assert context.memory_extraction_enabled is True
    assert context.structured_output_method == "json_schema"
    chat_runtime.aclose.assert_awaited_once()


@pytest.mark.anyio
async def test_studio_graph_fails_clearly_without_provider(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def fake_create_chat_runtime() -> None:
        return None

    monkeypatch.setattr(studio, "create_chat_runtime", fake_create_chat_runtime)

    with pytest.raises(
        LangChainNotConfiguredError,
        match="no API key",
    ):
        await studio.build_studio_graph().ainvoke(
            {
                "messages": [
                    HumanMessage(content="推荐九州"),
                ]
            },
            config={
                "configurable": {
                    "thread_id": str(uuid.uuid4()),
                }
            },
        )


class InterruptingStudioGraph:
    def __init__(self) -> None:
        self.paused = False
        self.resumed = False
        self.calls: list[object] = []
        self.interrupt = LangGraphInterrupt(
            id="budget-interrupt-1",
            value={
                "reason": "budget_conflict",
                "message": "当前方案超出预算。",
            },
            response_schema=BudgetDecision.model_json_schema(),
        )

    async def aget_state(self, config: object) -> SimpleNamespace:
        del config
        interrupts = (self.interrupt,) if self.paused and not self.resumed else ()
        return SimpleNamespace(
            values={},
            interrupts=interrupts,
        )

    async def ainvoke(
        self,
        graph_input: object,
        *,
        config: object,
        context: object,
    ) -> dict[str, object]:
        del config, context
        self.calls.append(graph_input)

        if isinstance(graph_input, Command):
            self.resumed = True
            return {
                "messages": [
                    AIMessage(
                        content="已按确认后的预算生成行程。",
                    )
                ]
            }

        self.paused = True
        return {
            "messages": [
                HumanMessage(
                    content="帮我规划成都三天，预算五千。",
                )
            ],
            "__interrupt__": (self.interrupt,),
        }


@pytest.mark.anyio
async def test_studio_graph_bridges_interrupt_and_resume(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat_runtime = SimpleNamespace(
        provider="deepseek",
        model=SimpleNamespace(),
        max_output_tokens=8192,
        aclose=AsyncMock(),
    )
    tool_runtime = SimpleNamespace(
        places_provider=None,
        weather_provider=None,
        mcp_tools=(),
        http_client=SimpleNamespace(
            aclose=AsyncMock(),
        ),
    )
    production_graph = InterruptingStudioGraph()

    async def fake_create_chat_runtime() -> SimpleNamespace:
        return chat_runtime

    async def fake_create_tool_runtime() -> SimpleNamespace:
        return tool_runtime

    monkeypatch.setattr(studio, "create_chat_runtime", fake_create_chat_runtime)
    monkeypatch.setattr(
        studio,
        "create_travel_tool_runtime",
        fake_create_tool_runtime,
    )
    monkeypatch.setattr(
        studio,
        "build_concierge_graph",
        lambda **_kwargs: production_graph,
    )

    graph = studio.build_studio_graph(
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {
        "configurable": {
            "thread_id": str(uuid.uuid4()),
        }
    }

    paused = cast(
        dict[str, object],
        await graph.ainvoke(
            {"messages": [HumanMessage(content="帮我规划成都三天，预算五千。")]},
            config=config,
        ),
    )
    assert "__interrupt__" in paused

    result = await graph.ainvoke(
        Command(
            resume={
                "action": "keep_budget",
            }
        ),
        config=config,
    )

    assert result["messages"][-1].content == "已按确认后的预算生成行程。"
    assert isinstance(production_graph.calls[-1], Command)
    assert production_graph.calls[-1].resume == {
        "action": "keep_budget",
    }

import uuid
from datetime import UTC, datetime
from typing import Any, Literal

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import SimpleChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import RunnableConfig, RunnableLambda
from langgraph.checkpoint.memory import InMemorySaver
from pydantic import Field

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.planning import TurnRouteDecision
from tests.concierge.support import build_test_concierge_graph as build_concierge_graph

DEFAULT_USER_ID = uuid.UUID("9fcc7b9e-06a0-4dc4-9868-d27f5748674f")


class RecordingChatModel(SimpleChatModel):
    model_name: str = "recording-chat-model"
    seen_messages: list[tuple[BaseMessage, ...]] = Field(default_factory=list)
    response_text: str = "九州适合偏好自然风光、节奏舒缓的旅行。"
    route_decision: Literal["respond", "plan"] = "respond"

    def with_structured_output(
        self,
        schema,
        **kwargs: Any,
    ) -> Any:
        del kwargs
        if schema is not TurnRouteDecision:
            raise NotImplementedError(f"RecordingChatModel does not support schema {schema!r}")

        async def invoke(
            messages: list[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del messages, invoke_kwargs
            return {
                "raw": AIMessage(content=""),
                "parsed": TurnRouteDecision(route=self.route_decision),
                "parsing_error": None,
            }

        return RunnableLambda(invoke)

    def bind_tools(
        self,
        tools,
        **kwargs: Any,
    ) -> Any:
        del tools, kwargs
        return self

    def _call(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> str:
        del stop, run_manager, kwargs
        self.seen_messages.append(tuple(messages))
        return self.response_text

    @property
    def _llm_type(self) -> str:
        return "recording-chat-model"


def make_context(
    model: RecordingChatModel,
    *,
    user_id: uuid.UUID = DEFAULT_USER_ID,
    current_time: datetime | None = None,
    timezone: str = "UTC",
) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=user_id,
        current_time=current_time,
        timezone=timezone,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
    )


@pytest.mark.anyio
async def test_graph_appends_ai_message_and_injects_system_context() -> None:
    model = RecordingChatModel()
    graph = build_concierge_graph(chat_model=model)

    result = await graph.ainvoke(
        {"messages": [HumanMessage(content="我想去日本看自然风光。")]},
        context=make_context(model),
    )

    assert [message.type for message in result["messages"]] == ["human", "ai"]
    assert isinstance(result["messages"][-1], AIMessage)
    assert result["messages"][-1].content == model.response_text

    model_input = model.seen_messages[0]
    assert [message.type for message in model_input] == ["system", "human"]
    assert model_input[-1].content == "我想去日本看自然风光。"


@pytest.mark.anyio
async def test_graph_injects_trusted_current_time_in_configured_timezone() -> None:
    model = RecordingChatModel()
    graph = build_concierge_graph(chat_model=model)

    await graph.ainvoke(
        {"messages": [HumanMessage(content="明天适合去哪里？")]},
        context=make_context(
            model,
            current_time=datetime(2026, 12, 14, 10, 30, tzinfo=UTC),
            timezone="Asia/Shanghai",
        ),
    )

    system_message = model.seen_messages[-1][0]
    assert system_message.type == "system"
    assert "current_time: 2026-12-14T18:30:00+08:00" in str(
        system_message.content,
    )
    assert "timezone: Asia/Shanghai" in str(system_message.content)


@pytest.mark.anyio
async def test_messages_reducer_appends_instead_of_overwriting_history() -> None:
    model = RecordingChatModel()
    graph = build_concierge_graph(chat_model=model)
    existing_messages = [
        HumanMessage(content="我喜欢自然风光。"),
        AIMessage(content="你更倾向几月出发？"),
    ]

    result = await graph.ainvoke(
        {"messages": existing_messages},
        context=make_context(model),
    )

    assert len(result["messages"]) == 3
    assert result["messages"][:2] == existing_messages
    assert result["messages"][-1].content == model.response_text


@pytest.mark.anyio
async def test_graph_receives_full_history_on_the_third_turn() -> None:
    model = RecordingChatModel()
    graph = build_concierge_graph(chat_model=model)
    context = make_context(model)

    first_turn = await graph.ainvoke(
        {"messages": [HumanMessage(content="我想去日本旅游。")]},
        context=context,
    )
    second_turn = await graph.ainvoke(
        {
            "messages": [
                *first_turn["messages"],
                HumanMessage(content="我喜欢自然风光，不想太赶。"),
            ]
        },
        context=context,
    )
    await graph.ainvoke(
        {
            "messages": [
                *second_turn["messages"],
                HumanMessage(content="那九州有哪些推荐？"),
            ]
        },
        context=context,
    )

    assert [message.type for message in model.seen_messages[-1]] == [
        "system",
        "human",
        "ai",
        "human",
        "ai",
        "human",
    ]
    assert model.seen_messages[-1][-1].content == "那九州有哪些推荐？"


@pytest.mark.anyio
async def test_checkpointer_restores_history_for_the_same_thread() -> None:
    model = RecordingChatModel()
    graph = build_concierge_graph(
        chat_model=model,
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {"configurable": {"thread_id": "japan-trip"}}
    context = make_context(model)

    await graph.ainvoke(
        {"messages": [HumanMessage(content="我想去日本旅游。")]},
        config=config,
        context=context,
    )
    result = await graph.ainvoke(
        {"messages": [HumanMessage(content="我喜欢自然风光，不想太赶。")]},
        config=config,
        context=context,
    )

    assert [message.type for message in result["messages"]] == [
        "human",
        "ai",
        "human",
        "ai",
    ]
    assert [message.type for message in model.seen_messages[-1]] == [
        "system",
        "human",
        "ai",
        "human",
    ]


@pytest.mark.anyio
async def test_checkpointer_isolates_messages_between_threads() -> None:
    model = RecordingChatModel()
    graph = build_concierge_graph(
        chat_model=model,
        checkpointer=InMemorySaver(),
    )
    context = make_context(model)
    japan_config: RunnableConfig = {"configurable": {"thread_id": "japan-trip"}}
    kyushu_config: RunnableConfig = {"configurable": {"thread_id": "kyushu-trip"}}

    await graph.ainvoke(
        {"messages": [HumanMessage(content="我想去日本旅游。")]},
        config=japan_config,
        context=context,
    )
    result = await graph.ainvoke(
        {"messages": [HumanMessage(content="那九州有哪些推荐？")]},
        config=kyushu_config,
        context=context,
    )

    assert [message.type for message in result["messages"]] == ["human", "ai"]
    assert [message.type for message in model.seen_messages[-1]] == [
        "system",
        "human",
    ]


@pytest.mark.anyio
async def test_checkpointer_requires_a_thread_configuration() -> None:
    model = RecordingChatModel()
    graph = build_concierge_graph(
        chat_model=model,
        checkpointer=InMemorySaver(),
    )

    with pytest.raises(ValueError, match="Checkpointer requires"):
        await graph.ainvoke(
            {"messages": [HumanMessage(content="我想去日本旅游。")]},
            context=make_context(model),
        )

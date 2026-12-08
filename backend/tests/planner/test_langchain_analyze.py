from collections.abc import Sequence
from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.runnables import RunnableLambda
from langgraph.runtime import Runtime

from app.agent.trace import AgentRunTrace
from app.llm_langchain.factory import LangChainProvider
from app.planner.config import planner_settings
from app.planner.context import PlannerContext
from app.planner.models import TravelRequestDraft
from app.planner.nodes import analyze_requirements
from app.planner.state import TravelState


class FakeStructuredChatModel:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.calls: list[dict[str, Any]] = []
        self.messages: Sequence[BaseMessage] | None = None
        self.invoke_kwargs: dict[str, Any] = {}

    def with_structured_output(self, schema, **kwargs):
        self.calls.append({"schema": schema, **kwargs})

        def respond(
            messages: Sequence[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            self.messages = messages
            self.invoke_kwargs = invoke_kwargs
            return self.payload

        return RunnableLambda(respond)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("provider", "expected_method", "expected_strict"),
    [
        ("deepseek", "json_schema", None),
        ("glm", "function_calling", False),
    ],
)
async def test_analyze_requirements_uses_langchain_structured_output(
    provider: LangChainProvider,
    expected_method: str,
    expected_strict: bool | None,
) -> None:
    payload = {
        "raw": AIMessage(
            content="",
            usage_metadata=UsageMetadata(
                input_tokens=10,
                output_tokens=5,
                total_tokens=15,
            ),
        ),
        "parsed": TravelRequestDraft(
            destination="里斯本",
            days=5,
        ),
        "parsing_error": None,
    }
    chat_model = FakeStructuredChatModel(payload)
    context = PlannerContext(
        chat_model=cast(BaseChatModel, chat_model),
        langchain_provider=provider,
        current_time=datetime(2026, 12, 8, tzinfo=UTC),
        timezone="Asia/Shanghai",
        trace=AgentRunTrace(),
        planner_settings=planner_settings,
        history=(
            HumanMessage(content="上一轮用户消息"),
            AIMessage(content="上一轮助手消息"),
        ),
        max_total_tokens=100,
    )
    graph_runtime = cast(
        Runtime[PlannerContext],
        SimpleNamespace(context=context),
    )

    update = await analyze_requirements(
        cast(TravelState, {"user_message": "去里斯本玩 5 天"}),
        graph_runtime,
    )

    assert update["request_draft"].destination == "里斯本"
    assert update["request_draft"].days == 5
    assert chat_model.calls == [
        {
            "schema": TravelRequestDraft,
            "method": expected_method,
            "strict": expected_strict,
            "include_raw": True,
        }
    ]
    assert chat_model.messages is not None
    assert [message.type for message in chat_model.messages] == [
        "system",
        "human",
        "ai",
        "human",
    ]
    assert chat_model.messages[-1].content == "去里斯本玩 5 天"
    system_message = chat_model.messages[0]
    assert isinstance(system_message.content, str)
    if expected_method == "function_calling":
        assert "calling the structured output tool `TravelRequestDraft`" in system_message.content
    else:
        assert "calling the structured output tool" not in system_message.content
    assert chat_model.invoke_kwargs == {
        "max_tokens": 2048,
        "temperature": 0.0,
    }
    assert context.trace.steps == 1
    assert context.trace.usage.input_tokens == 10
    assert context.trace.usage.output_tokens == 5

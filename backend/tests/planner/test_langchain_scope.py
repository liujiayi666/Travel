from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any, cast

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.runnables import RunnableLambda

from app.agent.trace import AgentRunTrace
from app.llm_langchain.factory import LangChainProvider
from app.planner.config import planner_settings
from app.planner.context import PlannerContext
from app.planner.models import PlannerScopeDecision
from app.planner.scope import classify_planner_scope


class FakeStructuredChatModel:
    def __init__(self, decision: PlannerScopeDecision) -> None:
        self.decision = decision
        self.calls: list[dict[str, Any]] = []
        self.messages: Sequence[BaseMessage] | None = None
        self.invoke_kwargs: dict[str, Any] = {}

    def with_structured_output(self, schema, **kwargs):
        self.calls.append({"schema": schema, **kwargs})

        async def respond(
            messages: Sequence[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            self.messages = messages
            self.invoke_kwargs = invoke_kwargs
            return {
                "raw": AIMessage(
                    content="",
                    usage_metadata=UsageMetadata(
                        input_tokens=8,
                        output_tokens=2,
                        total_tokens=10,
                    ),
                ),
                "parsed": self.decision,
                "parsing_error": None,
            }

        return RunnableLambda(respond)


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("provider", "expected_method", "expected_strict"),
    [
        ("deepseek", "json_schema", None),
        ("glm", "function_calling", False),
    ],
)
async def test_classify_planner_scope_uses_tiny_structured_output(
    provider: LangChainProvider,
    expected_method: str,
    expected_strict: bool | None,
) -> None:
    chat_model = FakeStructuredChatModel(PlannerScopeDecision(is_travel_planning=True))
    context = PlannerContext(
        chat_model=cast(BaseChatModel, chat_model),
        langchain_provider=provider,
        current_time=datetime(2026, 12, 8, tzinfo=UTC),
        timezone="Asia/Shanghai",
        trace=AgentRunTrace(),
        planner_settings=planner_settings,
        history=(HumanMessage(content="之前正在讨论去里斯本"),),
        max_total_tokens=100,
    )

    decision = await classify_planner_scope(context, user_message="把行程改成五天")

    assert decision.is_travel_planning is True
    assert chat_model.calls == [
        {
            "schema": PlannerScopeDecision,
            "method": expected_method,
            "strict": expected_strict,
            "include_raw": True,
        }
    ]
    assert chat_model.messages is not None
    assert [message.type for message in chat_model.messages] == ["system", "human", "human"]
    assert chat_model.invoke_kwargs == {
        "max_tokens": 256,
        "temperature": 0.0,
    }
    assert context.trace.steps == 1
    assert context.trace.model_responses[0].node == "classify_scope"
    assert context.trace.usage.input_tokens == 8
    assert context.trace.usage.output_tokens == 2

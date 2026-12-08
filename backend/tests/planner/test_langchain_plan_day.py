from collections.abc import Sequence
from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any, cast

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.runnables import RunnableLambda
from langgraph.runtime import Runtime

from app.agent.trace import AgentRunTrace
from app.llm_langchain.factory import LangChainProvider
from app.planner.config import planner_settings
from app.planner.context import PlannerContext
from app.planner.models import (
    DayPlanDraft,
    ItineraryActivity,
    RequirementGateResult,
    TravelRequest,
)
from app.planner.nodes import plan_day
from app.planner.state import TravelState


class FakeStructuredChatModel:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.calls: list[dict[str, Any]] = []
        self.messages: Sequence[BaseMessage] | None = None

    def with_structured_output(self, schema, **kwargs):
        self.calls.append({"schema": schema, **kwargs})

        def respond(
            messages: Sequence[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            self.messages = messages
            return self.payload

        return RunnableLambda(respond)


def make_context(
    chat_model: FakeStructuredChatModel,
    provider: LangChainProvider,
    trace: AgentRunTrace,
) -> PlannerContext:
    return PlannerContext(
        chat_model=cast(BaseChatModel, chat_model),
        langchain_provider=provider,
        current_time=datetime(2026, 12, 8, tzinfo=UTC),
        timezone="Asia/Shanghai",
        trace=trace,
        planner_settings=planner_settings,
        max_total_tokens=100,
    )


def make_state() -> TravelState:
    request = TravelRequest(
        destination="里斯本",
        days=1,
        travelers=2,
        start_date=date(2026, 12, 20),
        travel_style="balanced",
        currency="CNY",
    )
    return cast(
        TravelState,
        {
            "user_message": "去里斯本玩一天",
            "requirements": RequirementGateResult(
                request=request,
                assumptions=(),
                warnings=(),
                issues=(),
                clarification_question=None,
                status="request_ready",
            ),
            "current_day_number": 1,
            "repair_mode": False,
            "day_plans": (),
            "day_planning_attempts": (0,),
        },
    )


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("provider", "expected_method", "expected_strict"),
    [
        ("deepseek", "json_schema", None),
        ("glm", "function_calling", False),
    ],
)
async def test_plan_day_uses_langchain_structured_output(
    provider: LangChainProvider,
    expected_method: str,
    expected_strict: bool | None,
) -> None:
    payload = {
        "raw": AIMessage(
            content="",
            usage_metadata=UsageMetadata(
                input_tokens=20,
                output_tokens=10,
                total_tokens=30,
            ),
        ),
        "parsed": DayPlanDraft(
            title="里斯本旧城",
            activities=(
                ItineraryActivity(
                    title="阿尔法玛漫步",
                    description="步行探索旧城。",
                    location="阿尔法玛",
                    time_of_day="morning",
                ),
            ),
            cost_items=(),
            planning_notes=(),
        ),
        "parsing_error": None,
    }
    chat_model = FakeStructuredChatModel(payload)
    trace = AgentRunTrace()
    context = make_context(chat_model, provider, trace)
    graph_runtime = cast(
        Runtime[PlannerContext],
        SimpleNamespace(context=context),
    )

    update = await plan_day(make_state(), graph_runtime)

    assert update["current_day_plan"] is payload["parsed"]
    assert update["day_planning_attempts"] == (1,)
    assert update["total_planning_attempts"] == 1
    assert chat_model.calls == [
        {
            "schema": DayPlanDraft,
            "method": expected_method,
            "strict": expected_strict,
            "include_raw": True,
        }
    ]
    assert chat_model.messages is not None
    system_message = chat_model.messages[0]
    assert isinstance(system_message.content, str)
    if expected_method == "function_calling":
        assert "calling the structured output tool `DayPlanDraft`" in system_message.content
    else:
        assert "calling the structured output tool" not in system_message.content
    assert trace.steps == 1
    assert trace.usage.input_tokens == 20
    assert trace.usage.output_tokens == 10

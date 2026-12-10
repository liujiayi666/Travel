import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.runnables import RunnableLambda

from app.agent.trace import AgentRunTrace
from app.planner.config import PlannerSettings
from app.planner.context import PlannerContext
from app.planner.light_models import (
    ConversationSummary,
    DurableTravelPreferences,
    PlannerAnalysis,
)
from app.planner.light_nodes import (
    analyze_request,
    compress_context,
    finalize,
    validate_request,
)
from app.planner.models import (
    ItineraryActivity,
    ItineraryDay,
    RequirementGateResult,
    TravelPlan,
    TravelRequest,
    TravelRequestDraft,
)


class FakeStructuredChatModel:
    def __init__(self, payloads: dict[type, Any]) -> None:
        self.payloads = payloads
        self.schemas: list[type] = []

    def with_structured_output(self, schema, **kwargs):
        del kwargs
        self.schemas.append(schema)

        async def respond(
            messages: Sequence[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del messages, invoke_kwargs
            payload = self.payloads[schema]
            if isinstance(payload, Exception):
                raise payload
            return {
                "raw": AIMessage(
                    content="",
                    usage_metadata=UsageMetadata(
                        input_tokens=10,
                        output_tokens=2,
                        total_tokens=12,
                    ),
                ),
                "parsed": payload,
                "parsing_error": None,
            }

        return RunnableLambda(respond)


class FakeStore:
    def __init__(self) -> None:
        self.values: dict[tuple[tuple[str, ...], str], dict[str, Any]] = {}

    async def aget(self, namespace: tuple[str, ...], key: str):
        value = self.values.get((namespace, key))
        return SimpleNamespace(value=value) if value is not None else None

    async def aput(
        self,
        namespace: tuple[str, ...],
        key: str,
        value: dict[str, Any],
    ) -> None:
        self.values[(namespace, key)] = value

    async def asearch(self, namespace: tuple[str, ...], *, limit: int = 10):
        return [
            SimpleNamespace(key=key, value=value)
            for (stored_namespace, key), value in self.values.items()
            if stored_namespace == namespace
        ][:limit]


def make_context(chat_model: FakeStructuredChatModel) -> PlannerContext:
    return PlannerContext(
        chat_model=cast(BaseChatModel, chat_model),
        langchain_provider="deepseek",
        current_time=datetime(2026, 12, 9, tzinfo=UTC),
        timezone="Asia/Shanghai",
        trace=AgentRunTrace(),
        planner_settings=PlannerSettings(),
        user_id=uuid.uuid4(),
        max_context_chars=16_000,
    )


def make_ready_request() -> RequirementGateResult:
    request = TravelRequest(
        destination="杭州",
        days=2,
        travelers=2,
        budget=Decimal(5000),
        currency="CNY",
        travel_style="balanced",
    )
    return RequirementGateResult(
        request=request,
        assumptions=(),
        warnings=(),
        issues=(),
        clarification_question=None,
        status="request_ready",
    )


@pytest.mark.anyio
async def test_compression_failure_degrades_to_bounded_tail() -> None:
    model = FakeStructuredChatModel(
        {ConversationSummary: RuntimeError("summary provider unavailable")}
    )
    context = make_context(model)
    history = tuple(HumanMessage(content="x" * 1_000, id=f"message-{index}") for index in range(50))

    update = await compress_context(
        {"user_message": "继续", "history": history},
        cast(Any, SimpleNamespace(context=context)),
    )

    bounded_history = update["history"]
    assert 0 < sum(len(message.content) for message in bounded_history) <= 15_998
    assert "conversation_summary" not in update


@pytest.mark.anyio
async def test_compression_reserves_space_for_summary_and_current_message() -> None:
    model = FakeStructuredChatModel({ConversationSummary: ConversationSummary(summary="s" * 2_000)})
    context = make_context(model)
    history = tuple(HumanMessage(content="x" * 1_000, id=f"message-{index}") for index in range(50))

    update = await compress_context(
        {"user_message": "继续", "history": history},
        cast(Any, SimpleNamespace(context=context)),
    )

    total_chars = (
        len(update["conversation_summary"])
        + sum(len(message.content) for message in update["history"])
        + len("继续")
    )
    assert total_chars <= context.max_context_chars
    assert update["summary_through_message_id"] == "message-41"


@pytest.mark.anyio
async def test_one_off_traveler_count_is_not_persisted_as_a_default() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=2,
                    travelers=3,
                    budget=Decimal(5000),
                    currency="CNY",
                ),
            )
        }
    )
    store = FakeStore()
    context = make_context(model)

    await validate_request(
        {
            "request_draft": TravelRequestDraft(
                destination="杭州",
                days=2,
                travelers=3,
                budget=Decimal(5000),
                currency="CNY",
            ),
            "durable_preferences": None,
            "user_message": "我一般两个人，这次三个人去杭州",
        },
        cast(Any, SimpleNamespace(context=context, store=store)),
    )

    assert store.values == {}


@pytest.mark.anyio
async def test_explicit_durable_preferences_are_persisted() -> None:
    model = FakeStructuredChatModel({})
    store = FakeStore()
    context = make_context(model)

    await validate_request(
        {
            "request_draft": TravelRequestDraft(
                destination="杭州",
                days=2,
                travelers=2,
                budget=Decimal(5000),
                currency="CNY",
            ),
            "durable_preferences": DurableTravelPreferences(travelers=3),
            "user_message": "以后默认按三个人规划",
        },
        cast(Any, SimpleNamespace(context=context, store=store)),
    )

    assert list(store.values.values()) == [{"value": 3}]


@pytest.mark.anyio
async def test_saved_preferences_are_used_only_for_missing_request_fields() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=2,
                ),
            )
        }
    )
    store = FakeStore()
    context = make_context(model)
    namespace = ("users", str(context.user_id), "travel_preferences")
    store.values[(namespace, "travelers")] = {"value": 3}

    update = await analyze_request(
        {
            "user_message": "杭州两天怎么安排",
            "history": (),
        },
        cast(Any, SimpleNamespace(context=context, store=store)),
    )

    assert update["request_draft"].travelers == 3


@pytest.mark.anyio
async def test_explicit_preferences_are_saved_even_when_trip_needs_clarification() -> None:
    model = FakeStructuredChatModel({})
    store = FakeStore()
    context = make_context(model)

    result = await validate_request(
        {
            "request_draft": TravelRequestDraft(),
            "durable_preferences": DurableTravelPreferences(travelers=3),
            "user_message": "以后默认三个人",
        },
        cast(Any, SimpleNamespace(context=context, store=store)),
    )

    assert result["requirements"].status == "needs_clarification"
    assert list(store.values.values()) == [{"value": 3}]


def test_finalize_uses_real_newlines() -> None:
    plan = TravelPlan(
        title="杭州两日",
        summary="城市漫步",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                itinerary_date=None,
                title="第一天",
                activities=(
                    ItineraryActivity(
                        title="西湖",
                        description="沿湖散步",
                        location="杭州",
                        time_of_day="morning",
                    ),
                ),
                notes=(),
            ),
        ),
        cost_items=(),
        planning_notes=(),
        estimated_total=Decimal(0),
    )

    result = finalize(
        {
            "user_message": "杭州一天怎么安排",
            "is_travel_planning": True,
            "requirements": make_ready_request(),
            "plan": plan,
            "plan_issues": (),
        }
    )

    assert "\n" in result["final_message"]
    assert "\\n" not in result["final_message"]

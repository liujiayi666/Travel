import uuid
from collections.abc import Sequence
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.runnables import RunnableLambda

from app.agent.trace import AgentRunTrace
from app.planner.config import PlannerSettings
from app.planner.context import PlannerContext
from app.planner.graph import build_travel_planner_graph
from app.planner.light_models import ItineraryChunkDraft, PlannerAnalysis
from app.planner.models import DayPlanDraft, TravelRequestDraft


class FakeStructuredChatModel:
    def __init__(self, payloads: dict[type, Any]) -> None:
        self.payloads = payloads
        self.schemas: list[type] = []
        self.invocations: list[type] = []

    def with_structured_output(self, schema, **kwargs):
        del kwargs
        self.schemas.append(schema)

        async def respond(
            messages: Sequence[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del messages, invoke_kwargs
            self.invocations.append(schema)
            payload = self.payloads[schema]
            if isinstance(payload, list):
                payload = payload.pop(0)
            return {
                "raw": AIMessage(
                    content="",
                    usage_metadata=UsageMetadata(
                        input_tokens=10,
                        output_tokens=5,
                        total_tokens=15,
                    ),
                ),
                "parsed": payload,
                "parsing_error": None,
            }

        return RunnableLambda(respond)


def make_context(chat_model: FakeStructuredChatModel) -> PlannerContext:
    return PlannerContext(
        chat_model=cast(BaseChatModel, chat_model),
        langchain_provider="deepseek",
        current_time=datetime(2026, 12, 9, tzinfo=UTC),
        timezone="Asia/Shanghai",
        trace=AgentRunTrace(),
        planner_settings=PlannerSettings(),
        user_id=uuid.uuid4(),
    )


def make_day(title: str) -> DayPlanDraft:
    return DayPlanDraft(
        title=title,
        activities=(),
        cost_items=(),
        planning_notes=(),
    )


@pytest.mark.anyio
async def test_graph_generates_complete_itinerary_with_real_newlines() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=2,
                    travelers=2,
                    budget=Decimal(5000),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: ItineraryChunkDraft(
                days=(make_day("西湖"), make_day("灵隐寺")),
            ),
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {
            "user_message": "杭州两天怎么安排",
            "history": (),
            "request_draft": None,
            "durable_preferences": None,
            "requirements": None,
            "plan": None,
            "plan_issues": (),
            "final_message": "",
            "is_travel_planning": False,
        },
        context=context,
    )

    assert result["is_travel_planning"] is True
    assert result["plan"].days[0].day_number == 1
    assert result["plan"].days[1].day_number == 2
    assert "\n" in result["final_message"]
    assert "\\n" not in result["final_message"]
    assert model.schemas == [PlannerAnalysis, ItineraryChunkDraft]


@pytest.mark.anyio
async def test_graph_returns_out_of_scope_without_generating_itinerary() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=False,
                request=None,
            ),
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {"user_message": "你好", "history": ()},
        context=context,
    )

    assert result["is_travel_planning"] is False
    assert result.get("plan") is None
    assert "旅行规划" in result["final_message"]
    assert model.schemas == [PlannerAnalysis]


@pytest.mark.anyio
async def test_graph_batches_long_itineraries_into_bounded_calls() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=11,
                    travelers=2,
                    budget=Decimal(20_000),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: [
                ItineraryChunkDraft(
                    days=tuple(make_day(f"第 {day} 天") for day in range(1, 11)),
                ),
                ItineraryChunkDraft(
                    days=(make_day("第 11 天"),),
                ),
            ],
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {
            "user_message": "杭州十一天怎么安排",
            "history": (),
        },
        context=context,
    )

    assert len(result["plan"].days) == 11
    assert result["plan"].days[-1].day_number == 11
    assert model.invocations == [
        PlannerAnalysis,
        ItineraryChunkDraft,
        ItineraryChunkDraft,
    ]

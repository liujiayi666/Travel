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

from app.agents.planner.config import PlannerSettings
from app.agents.planner.context import PlannerContext
from app.agents.planner.graph import build_travel_planner_graph
from app.agents.planner.models import (
    CostItem,
    DayPlanDraft,
    ItineraryActivity,
    TravelRequestDraft,
)
from app.agents.planner.schemas import ItineraryChunkDraft, PlannerAnalysis
from app.agents.trace import AgentRunTrace


class FakeStructuredChatModel:
    def __init__(self, payloads: dict[type, Any]) -> None:
        self.payloads = payloads
        self.schemas: list[type] = []
        self.invocations: list[type] = []
        self.messages: list[tuple[BaseMessage, ...]] = []

    def with_structured_output(self, schema, **kwargs):
        del kwargs
        self.schemas.append(schema)

        async def respond(
            messages: Sequence[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del invoke_kwargs
            self.messages.append(tuple(messages))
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


def make_context(
    chat_model: FakeStructuredChatModel,
    *,
    planner_settings: PlannerSettings | None = None,
) -> PlannerContext:
    return PlannerContext(
        chat_model=cast(BaseChatModel, chat_model),
        langchain_provider="deepseek",
        current_time=datetime(2026, 12, 9, tzinfo=UTC),
        timezone="Asia/Shanghai",
        trace=AgentRunTrace(),
        planner_settings=planner_settings or PlannerSettings(),
        user_id=uuid.uuid4(),
    )


def make_day(title: str, *, amount: Decimal = Decimal(100)) -> DayPlanDraft:
    return DayPlanDraft(
        title=title,
        activities=(
            ItineraryActivity(
                title=f"{title}游览",
                description="安排一次轻松的游览。",
                location=title,
                time_of_day="morning",
            ),
        ),
        cost_items=(
            CostItem(
                category="activities",
                label="活动费用",
                amount=amount,
                basis="规划估算",
            ),
        ),
        planning_notes=(),
    )


def make_invalid_day(title: str) -> DayPlanDraft:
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


@pytest.mark.anyio
async def test_graph_repairs_an_invalid_plan_once() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=1,
                    travelers=2,
                    budget=Decimal(5000),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: [
                ItineraryChunkDraft(
                    days=(make_invalid_day("杭州第一天"),),
                ),
                ItineraryChunkDraft(
                    days=(make_day("杭州第一天"),),
                ),
            ],
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {
            "user_message": "杭州一天怎么安排",
            "history": (),
        },
        context=context,
    )

    assert result["plan_repair_attempts"] == 1
    assert result["plan_issues"] == ()
    assert model.invocations == [
        PlannerAnalysis,
        ItineraryChunkDraft,
        ItineraryChunkDraft,
    ]
    assert "待确认事项" not in result["final_message"]


@pytest.mark.anyio
async def test_graph_stops_after_the_plan_repair_limit() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=1,
                    travelers=2,
                    budget=Decimal(5000),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: [
                ItineraryChunkDraft(
                    days=(make_invalid_day("杭州第一天"),),
                ),
                ItineraryChunkDraft(
                    days=(make_invalid_day("杭州第一天"),),
                ),
            ],
        }
    )
    context = make_context(
        model,
        planner_settings=PlannerSettings(
            max_plan_repair_attempts=1,
        ),
    )
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {
            "user_message": "杭州一天怎么安排",
            "history": (),
        },
        context=context,
    )

    assert result["plan_repair_attempts"] == 1
    assert len(result["plan_issues"]) > 0
    assert model.invocations == [
        PlannerAnalysis,
        ItineraryChunkDraft,
        ItineraryChunkDraft,
    ]
    assert "待确认事项" in result["final_message"]


@pytest.mark.anyio
async def test_graph_defers_initial_budget_conflict_to_concierge_hitl() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=1,
                    travelers=2,
                    budget=Decimal(50),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: ItineraryChunkDraft(
                days=(make_day("杭州第一天"),),
            ),
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {
            "user_message": "杭州一天怎么安排，预算五十。",
            "history": (),
        },
        context=context,
    )

    assert model.invocations == [PlannerAnalysis, ItineraryChunkDraft]
    assert result["plan_repair_attempts"] == 0
    assert [issue.code for issue in result["plan_issues"]] == ["budget_exceeded"]


@pytest.mark.anyio
async def test_graph_requires_requested_budget_categories_in_generation_prompt() -> None:
    included_costs = (
        CostItem(
            category="activities",
            label="活动费用",
            amount=Decimal(100),
            basis="规划估算",
        ),
        CostItem(
            category="round_trip_transport",
            label="两人往返交通",
            amount=Decimal(1800),
            basis="交通估算",
        ),
        CostItem(
            category="accommodation",
            label="住宿",
            amount=Decimal(200),
            basis="住宿估算",
        ),
    )
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="云南",
                    departure_city="北京",
                    days=1,
                    travelers=2,
                    budget=Decimal(5000),
                    budget_scope="total",
                    budget_includes=("round_trip_transport", "accommodation"),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: ItineraryChunkDraft(
                days=(
                    DayPlanDraft(
                        title="昆明第一天",
                        activities=(
                            ItineraryActivity(
                                title="游览翠湖",
                                description="市区轻松游览。",
                                location="翠湖",
                                time_of_day="morning",
                            ),
                        ),
                        cost_items=included_costs,
                        planning_notes=(),
                    ),
                ),
            ),
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    await graph.ainvoke(
        {
            "user_message": "北京到云南两个人1天包含往返住宿，预算5000。",
            "history": (),
        },
        context=context,
    )

    generation_prompt = "\n".join(str(message.content) for message in model.messages[1])
    assert "round_trip_transport" in generation_prompt
    assert "accommodation" in generation_prompt
    assert "mandatory cost requirement" in generation_prompt
    assert "Do not omit, understate" in generation_prompt


@pytest.mark.anyio
async def test_graph_repairs_budget_conflict_when_user_keeps_budget() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=1,
                    travelers=2,
                    budget=Decimal(50),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: [
                ItineraryChunkDraft(
                    days=(make_day("杭州第一天"),),
                ),
                ItineraryChunkDraft(
                    days=(make_day("杭州第一天", amount=Decimal(30)),),
                ),
            ],
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {
            "user_message": "杭州一天怎么安排，预算五十。",
            "history": (),
            "prioritize_low_cost": True,
        },
        context=context,
    )

    assert model.invocations == [
        PlannerAnalysis,
        ItineraryChunkDraft,
        ItineraryChunkDraft,
    ]
    assert result["plan_repair_attempts"] == 1
    assert result["plan_issues"] == ()
    assert result["plan"].estimated_total == Decimal(30)


@pytest.mark.anyio
async def test_graph_applies_trusted_budget_override() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=1,
                    travelers=2,
                    budget=Decimal(5000),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: ItineraryChunkDraft(
                days=(make_day("杭州第一天"),),
            ),
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    result = await graph.ainvoke(
        {
            "user_message": "杭州一天怎么安排",
            "history": (),
            "budget_override": Decimal(6500),
        },
        context=context,
    )

    assert result["requirements"].request.budget == Decimal(6500)


@pytest.mark.anyio
async def test_graph_adds_low_cost_instruction_when_requested() -> None:
    model = FakeStructuredChatModel(
        {
            PlannerAnalysis: PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=1,
                    travelers=2,
                    budget=Decimal(5000),
                    currency="CNY",
                ),
            ),
            ItineraryChunkDraft: ItineraryChunkDraft(
                days=(make_day("杭州第一天"),),
            ),
        }
    )
    context = make_context(model)
    graph = build_travel_planner_graph()

    await graph.ainvoke(
        {
            "user_message": "杭州一天怎么安排",
            "history": (),
            "prioritize_low_cost": True,
        },
        context=context,
    )

    prompt_text = "\n".join(
        str(message.content) for messages in model.messages for message in messages
    ).lower()
    assert "lower-cost" in prompt_text

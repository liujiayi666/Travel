import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

import pytest
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.runnables import RunnableLambda
from langchain_core.runnables.config import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.planner_adapter import (
    LangGraphPlannerRunner,
    get_concierge_planner_graph,
)
from app.agents.concierge.planning import TurnRouteDecision
from app.agents.planner.config import PlannerSettings
from app.agents.planner.models import (
    BudgetInclusion,
    BudgetScope,
    CostItem,
    DayPlanDraft,
    ItineraryActivity,
    TravelRequestDraft,
)
from app.agents.planner.schemas import ItineraryChunkDraft, PlannerAnalysis
from app.agents.trace import AgentRunTrace
from tests.concierge.support import build_test_concierge_graph as build_concierge_graph
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


class ScriptedPlannerModel:
    def __init__(
        self,
        *,
        budget: Decimal = Decimal(5000),
        budget_scope: BudgetScope | None = None,
        budget_includes: tuple[BudgetInclusion, ...] = (),
    ) -> None:
        self.budget = budget
        self.budget_scope: BudgetScope | None = budget_scope
        self.budget_includes = budget_includes
        self.schemas: list[type[Any]] = []

    def with_structured_output(
        self,
        schema: type[Any],
        **kwargs: Any,
    ) -> Any:
        del kwargs
        self.schemas.append(schema)

        async def invoke(
            messages: list[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del messages, invoke_kwargs
            return {
                "raw": AIMessage(
                    content="",
                    usage_metadata=UsageMetadata(
                        input_tokens=10,
                        output_tokens=5,
                        total_tokens=15,
                    ),
                ),
                "parsed": self._payload_for(schema),
                "parsing_error": None,
            }

        return RunnableLambda(invoke)

    def _payload_for(self, schema: type[Any]) -> Any:
        if schema is TurnRouteDecision:
            return TurnRouteDecision(route="plan")

        if schema is PlannerAnalysis:
            return PlannerAnalysis(
                is_travel_planning=True,
                request=TravelRequestDraft(
                    destination="杭州",
                    days=2,
                    travelers=2,
                    budget=self.budget,
                    budget_scope=self.budget_scope,
                    budget_includes=self.budget_includes,
                    currency="CNY",
                ),
            )

        if schema is ItineraryChunkDraft:
            cost = CostItem(
                category="activities",
                label="景点门票",
                amount=Decimal(100),
                basis="粗略估算",
            )
            first_day_costs: tuple[CostItem, ...] = (cost,)
            if "round_trip_transport" in self.budget_includes:
                first_day_costs = (
                    *first_day_costs,
                    CostItem(
                        category="round_trip_transport",
                        label="两人往返交通",
                        amount=Decimal(1800),
                        basis="往返交通估算",
                    ),
                )
            if "accommodation" in self.budget_includes:
                first_day_costs = (
                    *first_day_costs,
                    CostItem(
                        category="accommodation",
                        label="住宿",
                        amount=Decimal(200),
                        basis="两晚住宿估算",
                    ),
                )
            return ItineraryChunkDraft(
                days=(
                    DayPlanDraft(
                        title="杭州第一天",
                        activities=(
                            ItineraryActivity(
                                title="游览西湖",
                                description="沿湖散步。",
                                location="西湖",
                                time_of_day="morning",
                            ),
                        ),
                        cost_items=first_day_costs,
                        planning_notes=(),
                    ),
                    DayPlanDraft(
                        title="杭州第二天",
                        activities=(
                            ItineraryActivity(
                                title="游览灵隐寺",
                                description="参观寺院。",
                                location="灵隐寺",
                                time_of_day="morning",
                            ),
                        ),
                        cost_items=(cost,),
                        planning_notes=(),
                    ),
                ),
            )

        raise AssertionError(f"Unsupported structured schema: {schema!r}")


@pytest.mark.anyio
async def test_real_concierge_graph_delegates_to_real_planner_graph() -> None:
    model = ScriptedPlannerModel()
    trace = AgentRunTrace()
    current_time = datetime(2026, 12, 15, 10, 30, tzinfo=UTC)
    runner = LangGraphPlannerRunner(
        graph=get_concierge_planner_graph(),
        chat_model=cast(BaseChatModel, model),
        langchain_provider="deepseek",
        current_time=current_time,
        timezone="Asia/Shanghai",
        trace=trace,
        user_id=DEFAULT_USER_ID,
        planner_settings=PlannerSettings(),
    )
    message_id = uuid.uuid4()
    context = ConciergeContext(
        chat_model=cast(BaseChatModel, model),
        user_id=DEFAULT_USER_ID,
        assistant_message_id=message_id,
        current_time=current_time,
        timezone="Asia/Shanghai",
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        planner_runner=runner,
    )
    graph = build_concierge_graph(chat_model=RecordingChatModel())

    result = await graph.ainvoke(
        {
            "messages": [
                HumanMessage(content="帮我规划杭州两天，预算五千。"),
            ]
        },
        context=context,
    )

    assert result["route"] == "plan"
    outcome = result["planner_outcome"]
    assert outcome.status == "completed"
    assert outcome.plan is not None
    assert len(outcome.plan.days) == 2
    assert outcome.warnings == ()
    assert result["messages"][-1].id == str(message_id)
    assert "杭州" in result["messages"][-1].content
    assert model.schemas == [
        TurnRouteDecision,
        PlannerAnalysis,
        ItineraryChunkDraft,
    ]
    assert trace.steps == 2


@pytest.mark.anyio
async def test_real_concierge_graph_uses_included_costs_for_budget_hitl() -> None:
    model = ScriptedPlannerModel(
        budget=Decimal(1000),
        budget_scope="total",
        budget_includes=("round_trip_transport", "accommodation"),
    )
    trace = AgentRunTrace()
    current_time = datetime(2026, 12, 15, 10, 30, tzinfo=UTC)
    runner = LangGraphPlannerRunner(
        graph=get_concierge_planner_graph(),
        chat_model=cast(BaseChatModel, model),
        langchain_provider="deepseek",
        current_time=current_time,
        timezone="Asia/Shanghai",
        trace=trace,
        user_id=DEFAULT_USER_ID,
        planner_settings=PlannerSettings(),
    )
    context = ConciergeContext(
        chat_model=cast(BaseChatModel, model),
        user_id=DEFAULT_USER_ID,
        current_time=current_time,
        timezone="Asia/Shanghai",
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        planner_runner=runner,
        max_budget_conflict_resolutions=1,
    )
    graph = build_concierge_graph(
        chat_model=RecordingChatModel(),
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {
        "configurable": {
            "thread_id": str(uuid.uuid4()),
        }
    }

    await graph.ainvoke(
        {
            "messages": [
                HumanMessage(content="北京到云南两个人 3天包含往返住宿 一共预算1000"),
            ]
        },
        config=config,
        context=context,
    )

    snapshot = await graph.aget_state(config)
    assert len(snapshot.interrupts) == 1
    interrupt_value = snapshot.interrupts[0].value
    assert isinstance(interrupt_value, dict)
    assert interrupt_value["reason"] == "budget_conflict"
    assert interrupt_value["budget"] == "1000"
    assert interrupt_value["estimated_total"] == "2200"
    assert model.schemas == [
        TurnRouteDecision,
        PlannerAnalysis,
        ItineraryChunkDraft,
    ]


@pytest.mark.anyio
async def test_real_concierge_graph_pauses_for_real_planner_budget_conflict() -> None:
    model = ScriptedPlannerModel(budget=Decimal(150))
    trace = AgentRunTrace()
    current_time = datetime(2026, 12, 15, 10, 30, tzinfo=UTC)
    runner = LangGraphPlannerRunner(
        graph=get_concierge_planner_graph(),
        chat_model=cast(BaseChatModel, model),
        langchain_provider="deepseek",
        current_time=current_time,
        timezone="Asia/Shanghai",
        trace=trace,
        user_id=DEFAULT_USER_ID,
        planner_settings=PlannerSettings(),
    )
    context = ConciergeContext(
        chat_model=cast(BaseChatModel, model),
        user_id=DEFAULT_USER_ID,
        current_time=current_time,
        timezone="Asia/Shanghai",
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        planner_runner=runner,
        max_budget_conflict_resolutions=1,
    )
    graph = build_concierge_graph(
        chat_model=RecordingChatModel(),
        checkpointer=InMemorySaver(),
    )
    config: RunnableConfig = {
        "configurable": {
            "thread_id": str(uuid.uuid4()),
        }
    }

    await graph.ainvoke(
        {
            "messages": [
                HumanMessage(content="帮我规划杭州两天，预算一百五十。"),
            ]
        },
        config=config,
        context=context,
    )

    snapshot = await graph.aget_state(config)
    assert len(snapshot.interrupts) == 1
    interrupt_value = snapshot.interrupts[0].value
    assert isinstance(interrupt_value, dict)
    assert interrupt_value["reason"] == "budget_conflict"
    assert interrupt_value["budget"] == "150"
    assert interrupt_value["estimated_total"] == "200"
    assert model.schemas == [
        TurnRouteDecision,
        PlannerAnalysis,
        ItineraryChunkDraft,
    ]

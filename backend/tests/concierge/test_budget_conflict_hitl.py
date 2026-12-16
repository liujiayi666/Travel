import uuid
from decimal import Decimal

import pytest
from langchain_core.messages import HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.planner_adapter import (
    BudgetConflict,
    BudgetDecision,
    PlannerOutcome,
    PlannerRequest,
)
from app.agents.concierge.planning import (
    BUDGET_PLANNING_CANCELLED_MESSAGE,
    TurnRouteDecision,
)
from app.agents.concierge.state import ConciergeState
from tests.concierge.support import build_test_concierge_graph as build_concierge_graph
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel
from tests.concierge.test_turn_routing import RoutingChatModel


class SequencedPlannerRunner:
    def __init__(self, outcomes: list[PlannerOutcome]) -> None:
        self.outcomes = list(outcomes)
        self.requests: list[PlannerRequest] = []

    async def run(self, request: PlannerRequest) -> PlannerOutcome:
        self.requests.append(request)
        if not self.outcomes:
            raise AssertionError("Planner runner received an unexpected call")
        return self.outcomes.pop(0)


def make_conflict_outcome() -> PlannerOutcome:
    return PlannerOutcome(
        status="completed_with_warnings",
        message="成都行程已生成，但超出预算。",
        budget_conflict=BudgetConflict(
            budget=Decimal(5000),
            currency="CNY",
            estimated_total=Decimal(6200),
            over_by=Decimal(1200),
        ),
    )


def make_success_outcome() -> PlannerOutcome:
    return PlannerOutcome(
        status="completed",
        message="已按确认后的约束重新生成行程。",
    )


def make_context(
    runner: SequencedPlannerRunner,
    *,
    max_resolutions: int = 1,
) -> ConciergeContext:
    return ConciergeContext(
        chat_model=RoutingChatModel(
            decision=TurnRouteDecision(route="plan"),
        ),
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        planner_runner=runner,
        max_budget_conflict_resolutions=max_resolutions,
    )


def make_config() -> RunnableConfig:
    return {
        "configurable": {
            "thread_id": str(uuid.uuid4()),
        }
    }


def make_input() -> ConciergeState:
    return {
        "messages": [
            HumanMessage(content="帮我规划成都三天，预算五千。"),
        ]
    }


@pytest.mark.anyio
async def test_budget_conflict_pauses_and_replans_with_higher_budget() -> None:
    runner = SequencedPlannerRunner(
        [
            make_conflict_outcome(),
            make_success_outcome(),
        ]
    )
    graph = build_concierge_graph(
        chat_model=RecordingChatModel(),
        checkpointer=InMemorySaver(),
    )
    config = make_config()
    context = make_context(runner)

    await graph.ainvoke(
        make_input(),
        config=config,
        context=context,
    )

    paused = await graph.aget_state(config)
    assert len(paused.interrupts) == 1
    interrupt_value = paused.interrupts[0].value
    assert isinstance(interrupt_value, dict)
    assert interrupt_value["reason"] == "budget_conflict"
    assert "超过预算" in interrupt_value["message"]
    assert interrupt_value["budget"] == "5000"
    assert interrupt_value["estimated_total"] == "6200"
    assert interrupt_value["over_by"] == "1200"
    response_schema = paused.interrupts[0].response_schema
    assert isinstance(response_schema, dict)
    assert response_schema["type"] == "object"
    assert len(runner.requests) == 1
    assert runner.requests[0].budget_override is None

    result = await graph.ainvoke(
        Command(
            resume={
                "action": "raise_budget",
                "new_budget": "6200",
            }
        ),
        config=config,
        context=context,
    )

    assert result["budget_resolution"] == BudgetDecision(
        action="raise_budget",
        new_budget=Decimal(6200),
    )
    assert result["budget_resolution_attempts"] == 1
    assert result["messages"][-1].content == make_success_outcome().message
    assert len(runner.requests) == 2
    assert runner.requests[1].budget_override == Decimal(6200)
    assert runner.requests[1].prioritize_low_cost is False


@pytest.mark.anyio
async def test_budget_conflict_can_keep_budget_and_prioritize_low_cost() -> None:
    runner = SequencedPlannerRunner(
        [
            make_conflict_outcome(),
            make_success_outcome(),
        ]
    )
    graph = build_concierge_graph(
        chat_model=RecordingChatModel(),
        checkpointer=InMemorySaver(),
    )
    config = make_config()
    context = make_context(runner)

    await graph.ainvoke(
        make_input(),
        config=config,
        context=context,
    )
    await graph.ainvoke(
        Command(resume={"action": "keep_budget"}),
        config=config,
        context=context,
    )

    assert len(runner.requests) == 2
    assert runner.requests[1].budget_override == Decimal(5000)
    assert runner.requests[1].prioritize_low_cost is True


@pytest.mark.anyio
async def test_budget_conflict_cancel_skips_second_planner_call() -> None:
    runner = SequencedPlannerRunner(
        [
            make_conflict_outcome(),
        ]
    )
    graph = build_concierge_graph(
        chat_model=RecordingChatModel(),
        checkpointer=InMemorySaver(),
    )
    config = make_config()
    context = make_context(runner)

    await graph.ainvoke(
        make_input(),
        config=config,
        context=context,
    )
    result = await graph.ainvoke(
        Command(resume={"action": "cancel"}),
        config=config,
        context=context,
    )

    assert result["budget_resolution"].action == "cancel"
    assert result["messages"][-1].content == BUDGET_PLANNING_CANCELLED_MESSAGE
    assert len(runner.requests) == 1


@pytest.mark.anyio
async def test_budget_conflict_does_not_pause_again_after_resolution_limit() -> None:
    runner = SequencedPlannerRunner(
        [
            make_conflict_outcome(),
            make_conflict_outcome(),
        ]
    )
    graph = build_concierge_graph(
        chat_model=RecordingChatModel(),
        checkpointer=InMemorySaver(),
    )
    config = make_config()
    context = make_context(runner, max_resolutions=1)

    await graph.ainvoke(
        make_input(),
        config=config,
        context=context,
    )
    result = await graph.ainvoke(
        Command(resume={"action": "keep_budget"}),
        config=config,
        context=context,
    )

    snapshot = await graph.aget_state(config)
    assert snapshot.interrupts == ()
    assert result["budget_resolution_attempts"] == 1
    assert result["planner_outcome"].budget_conflict is not None
    assert result["messages"][-1].content == make_conflict_outcome().message
    assert len(runner.requests) == 2


@pytest.mark.anyio
async def test_budget_conflict_presents_without_pausing_when_feature_disabled() -> None:
    runner = SequencedPlannerRunner(
        [
            make_conflict_outcome(),
        ]
    )
    graph = build_concierge_graph(
        chat_model=RecordingChatModel(),
        checkpointer=InMemorySaver(),
    )
    config = make_config()
    context = make_context(runner, max_resolutions=0)

    result = await graph.ainvoke(
        make_input(),
        config=config,
        context=context,
    )

    snapshot = await graph.aget_state(config)
    assert snapshot.interrupts == ()
    assert result["messages"][-1].content == make_conflict_outcome().message
    assert len(runner.requests) == 1

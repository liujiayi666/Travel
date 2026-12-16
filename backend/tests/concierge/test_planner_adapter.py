from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, cast

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.agents.concierge.planner_adapter import (
    BudgetConflict,
    LangGraphPlannerRunner,
    PlannerRequest,
    planner_request_from_messages,
)
from app.agents.planner.config import PlannerSettings
from app.agents.planner.context import PlannerContext
from app.agents.planner.models import (
    ItineraryActivity,
    ItineraryDay,
    RequestAssumption,
    RequirementGateResult,
    TravelPlan,
    TravelRequest,
    ValidationIssue,
)
from app.agents.trace import AgentRunTrace
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


class RecordingPlannerGraph:
    def __init__(self, state: dict[str, object]) -> None:
        self.state = state
        self.inputs: list[dict[str, object]] = []
        self.contexts: list[PlannerContext] = []
        self.configs: list[dict[str, object]] = []

    async def ainvoke(
        self,
        input: dict[str, object],
        *,
        config: dict[str, object],
        context: PlannerContext,
    ) -> dict[str, object]:
        self.inputs.append(input)
        self.configs.append(config)
        self.contexts.append(context)
        return self.state


def make_runner(graph: RecordingPlannerGraph) -> LangGraphPlannerRunner:
    return LangGraphPlannerRunner(
        graph=cast(Any, graph),
        chat_model=RecordingChatModel(),
        langchain_provider="deepseek",
        current_time=datetime(2026, 12, 15, 10, 30, tzinfo=UTC),
        timezone="Asia/Shanghai",
        trace=AgentRunTrace(),
        user_id=DEFAULT_USER_ID,
        planner_settings=PlannerSettings(default_days=3),
    )


def test_planner_request_from_messages_keeps_history_before_latest_user() -> None:
    request = planner_request_from_messages(
        [
            HumanMessage(content="帮我规划成都三天。"),
            AIMessage(content="预算和人数是多少？"),
            HumanMessage(content="预算五千，两个人。"),
        ]
    )

    assert request.user_message == "预算五千，两个人。"
    assert [message.content for message in request.history] == [
        "帮我规划成都三天。",
        "预算和人数是多少？",
    ]


def test_planner_request_from_messages_requires_user_message() -> None:
    with pytest.raises(ValueError, match="user message"):
        planner_request_from_messages([AIMessage(content="上一轮回复")])


@pytest.mark.anyio
async def test_runner_maps_out_of_scope_to_completed_outcome() -> None:
    graph = RecordingPlannerGraph(
        {
            "is_travel_planning": False,
            "final_message": "我只处理旅行规划相关的问题。",
        }
    )
    runner = make_runner(graph)

    outcome = await runner.run(
        PlannerRequest(
            user_message="预算五千，两个人。",
            history=(HumanMessage(content="帮我规划成都三天。"),),
        )
    )

    assert outcome.status == "completed"
    assert outcome.message == "我只处理旅行规划相关的问题。"
    assert outcome.plan is None
    assert outcome.assumptions == ()
    assert outcome.warnings == ()
    assert outcome.budget_conflict is None

    assert graph.inputs[0]["user_message"] == "预算五千，两个人。"
    assert graph.inputs[0]["history"] == (HumanMessage(content="帮我规划成都三天。"),)
    assert graph.inputs[0]["plan"] is None
    assert graph.inputs[0]["plan_issues"] == ()
    assert graph.inputs[0]["budget_override"] is None
    assert graph.inputs[0]["prioritize_low_cost"] is False
    assert "configurable" not in graph.configs[0]

    context = graph.contexts[0]
    assert context.user_id == DEFAULT_USER_ID
    assert context.timezone == "Asia/Shanghai"
    assert context.planner_settings.default_days == 3


@pytest.mark.anyio
async def test_runner_maps_clarification_without_a_plan() -> None:
    requirements = RequirementGateResult(
        request=None,
        assumptions=(),
        warnings=(),
        issues=(),
        clarification_question="请告诉我旅行目的地。",
        status="needs_clarification",
    )
    graph = RecordingPlannerGraph(
        {
            "is_travel_planning": True,
            "requirements": requirements,
            "plan": None,
            "plan_issues": (),
            "final_message": "请告诉我旅行目的地。",
        }
    )

    outcome = await make_runner(graph).run(
        PlannerRequest(user_message="帮我规划三天。"),
    )

    assert outcome.status == "needs_clarification"
    assert outcome.message == "请告诉我旅行目的地。"
    assert outcome.plan is None


@pytest.mark.anyio
async def test_runner_maps_completed_plan_and_deduplicates_warnings() -> None:
    request = TravelRequest(
        destination="成都",
        days=1,
        travelers=2,
        travel_style="balanced",
    )
    warning = ValidationIssue(
        code="budget_tight",
        message="当前方案接近预算上限。",
    )
    requirements = RequirementGateResult(
        request=request,
        assumptions=(RequestAssumption(code="days_defaulted", message="默认三天。"),),
        warnings=(warning,),
        issues=(),
        clarification_question=None,
        status="request_ready",
    )
    plan = TravelPlan(
        title="成都一日行程",
        summary="城市漫游。",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                title="成都第一天",
                activities=(
                    ItineraryActivity(
                        title="逛宽窄巷子",
                        description="体验成都街巷。",
                        location="成都",
                        time_of_day="morning",
                    ),
                ),
            ),
        ),
        cost_items=(),
        estimated_total=Decimal(0),
    )
    graph = RecordingPlannerGraph(
        {
            "is_travel_planning": True,
            "requirements": requirements,
            "plan": plan,
            "plan_issues": (warning,),
            "final_message": "成都一日行程已生成。",
        }
    )

    outcome = await make_runner(graph).run(
        PlannerRequest(user_message="帮我规划成都一天。"),
    )

    assert outcome.status == "completed_with_warnings"
    assert outcome.message == "成都一日行程已生成。"
    assert outcome.plan == plan
    assert outcome.assumptions == requirements.assumptions
    assert outcome.warnings == (warning,)
    assert outcome.budget_conflict is None


@pytest.mark.anyio
async def test_runner_passes_trusted_budget_constraints_to_graph() -> None:
    graph = RecordingPlannerGraph(
        {
            "is_travel_planning": False,
            "final_message": "已完成。",
        }
    )

    await make_runner(graph).run(
        PlannerRequest(
            user_message="帮我规划成都一天。",
            budget_override=Decimal(6500),
            prioritize_low_cost=True,
        ),
    )

    assert graph.inputs[0]["budget_override"] == Decimal(6500)
    assert graph.inputs[0]["prioritize_low_cost"] is True


@pytest.mark.anyio
async def test_runner_maps_budget_conflict_from_plan_validation() -> None:
    request = TravelRequest(
        destination="成都",
        days=1,
        travelers=2,
        budget=Decimal(5000),
        currency="CNY",
        travel_style="balanced",
    )
    requirements = RequirementGateResult(
        request=request,
        assumptions=(),
        warnings=(),
        issues=(),
        clarification_question=None,
        status="request_ready",
    )
    plan = TravelPlan(
        title="成都一日行程",
        summary="城市漫游。",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                title="成都第一天",
                activities=(
                    ItineraryActivity(
                        title="逛宽窄巷子",
                        description="体验成都街巷。",
                        location="成都",
                        time_of_day="morning",
                    ),
                ),
            ),
        ),
        cost_items=(),
        estimated_total=Decimal(6200),
    )
    budget_issue = ValidationIssue(
        code="budget_exceeded",
        message="计划费用合计 6200.00 CNY，超过预算 5000.00 CNY。",
    )
    graph = RecordingPlannerGraph(
        {
            "is_travel_planning": True,
            "requirements": requirements,
            "plan": plan,
            "plan_issues": (budget_issue,),
            "final_message": "成都一日行程已生成。",
        }
    )

    outcome = await make_runner(graph).run(
        PlannerRequest(user_message="帮我规划成都一天。"),
    )

    assert outcome.status == "completed_with_warnings"
    assert outcome.budget_conflict == BudgetConflict(
        budget=Decimal(5000),
        currency="CNY",
        estimated_total=Decimal(6200),
        over_by=Decimal(1200),
    )


@pytest.mark.anyio
async def test_runner_rejects_invalid_planner_state() -> None:
    graph = RecordingPlannerGraph({"is_travel_planning": True})

    with pytest.raises(RuntimeError, match="final message"):
        await make_runner(graph).run(
            PlannerRequest(user_message="帮我规划成都三天。"),
        )

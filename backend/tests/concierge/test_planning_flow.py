import uuid

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.planner_adapter import PlannerOutcome, PlannerRequest
from app.agents.concierge.planning import TurnRouteDecision
from tests.concierge.support import build_test_concierge_graph as build_concierge_graph
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel
from tests.concierge.test_turn_routing import RoutingChatModel


class RecordingPlannerRunner:
    def __init__(self, outcome: PlannerOutcome) -> None:
        self.outcome = outcome
        self.requests: list[PlannerRequest] = []

    async def run(self, request: PlannerRequest) -> PlannerOutcome:
        self.requests.append(request)
        return self.outcome


def make_context(
    model: RecordingChatModel,
    *,
    planner_runner: RecordingPlannerRunner | None,
    assistant_message_id: uuid.UUID | None = None,
) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        assistant_message_id=assistant_message_id,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        planner_runner=planner_runner,
    )


@pytest.mark.anyio
async def test_graph_routes_planning_request_to_planner() -> None:
    message_id = uuid.uuid4()
    model = RoutingChatModel(
        decision=TurnRouteDecision(route="plan"),
    )
    outcome = PlannerOutcome(
        status="completed",
        message="成都三天行程已生成。",
    )
    runner = RecordingPlannerRunner(outcome)
    graph = build_concierge_graph(chat_model=model)

    result = await graph.ainvoke(
        {
            "messages": [
                HumanMessage(content="帮我规划成都三天，预算五千。"),
            ]
        },
        context=make_context(
            model,
            planner_runner=runner,
            assistant_message_id=message_id,
        ),
    )

    assert result["route"] == "plan"
    assert result["planner_outcome"] == outcome
    assert result["messages"][-1].content == outcome.message
    assert result["messages"][-1].id == str(message_id)
    assert len(runner.requests) == 1
    assert runner.requests[0].user_message == "帮我规划成都三天，预算五千。"


@pytest.mark.anyio
async def test_graph_routes_regular_question_to_respond_without_planner() -> None:
    model = RoutingChatModel(
        decision=TurnRouteDecision(route="respond"),
    )
    runner = RecordingPlannerRunner(
        PlannerOutcome(
            status="completed",
            message="不应被调用。",
        )
    )
    graph = build_concierge_graph(chat_model=model)

    result = await graph.ainvoke(
        {
            "messages": [
                HumanMessage(content="成都晚上适合去哪里？"),
            ]
        },
        context=make_context(model, planner_runner=runner),
    )

    assert result["route"] == "respond"
    assert "planner_outcome" not in result
    assert isinstance(result["messages"][-1], AIMessage)
    assert result["messages"][-1].content == model.response_text
    assert runner.requests == []


@pytest.mark.anyio
async def test_graph_fails_when_plan_route_has_no_planner_runner() -> None:
    model = RoutingChatModel(
        decision=TurnRouteDecision(route="plan"),
    )
    graph = build_concierge_graph(chat_model=model)

    with pytest.raises(RuntimeError, match="planner_runner"):
        await graph.ainvoke(
            {
                "messages": [
                    HumanMessage(content="帮我规划成都三天。"),
                ]
            },
            context=make_context(model, planner_runner=None),
        )

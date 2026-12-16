import uuid

import pytest
from langchain_core.messages import AIMessage, HumanMessage
from langgraph.runtime import Runtime
from langgraph.types import Command

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.planner_adapter import PlannerOutcome, PlannerRequest
from app.agents.concierge.planning import invoke_planner, present_planner_result
from app.agents.concierge.state import ConciergeState
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


class RecordingPlannerRunner:
    def __init__(self, outcome: PlannerOutcome) -> None:
        self.outcome = outcome
        self.requests: list[PlannerRequest] = []

    async def run(self, request: PlannerRequest) -> PlannerOutcome:
        self.requests.append(request)
        return self.outcome


def make_context(
    runner: RecordingPlannerRunner | None,
    *,
    assistant_message_id: uuid.UUID | None = None,
) -> ConciergeContext:
    return ConciergeContext(
        chat_model=RecordingChatModel(),
        user_id=DEFAULT_USER_ID,
        assistant_message_id=assistant_message_id,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        planner_runner=runner,
    )


def make_state() -> ConciergeState:
    return {
        "messages": [
            HumanMessage(content="帮我规划成都三天。"),
            AIMessage(content="预算和人数是多少？"),
            HumanMessage(content="预算五千，两个人。"),
        ]
    }


@pytest.mark.anyio
async def test_invoke_planner_builds_request_from_latest_user_turn() -> None:
    outcome = PlannerOutcome(
        status="completed",
        message="成都三天行程已生成。",
    )
    runner = RecordingPlannerRunner(outcome)

    result = await invoke_planner(
        make_state(),
        Runtime(context=make_context(runner)),
    )

    assert isinstance(result, Command)
    assert result.goto == "present_planner_result"
    assert result.update == {"planner_outcome": outcome}
    assert len(runner.requests) == 1
    assert runner.requests[0].user_message == "预算五千，两个人。"
    assert [message.content for message in runner.requests[0].history] == [
        "帮我规划成都三天。",
        "预算和人数是多少？",
    ]


@pytest.mark.anyio
async def test_invoke_planner_requires_configured_runner() -> None:
    with pytest.raises(RuntimeError, match="planner_runner"):
        await invoke_planner(
            make_state(),
            Runtime(context=make_context(None)),
        )


def test_present_planner_result_writes_final_ai_message_with_database_id() -> None:
    message_id = uuid.uuid4()
    outcome = PlannerOutcome(
        status="needs_clarification",
        message="请告诉我这次旅行的目的地。",
    )
    state = make_state()
    state["planner_outcome"] = outcome

    result = present_planner_result(
        state,
        Runtime(
            context=make_context(
                RecordingPlannerRunner(outcome),
                assistant_message_id=message_id,
            )
        ),
    )

    assert len(result["messages"]) == 1
    message = result["messages"][0]
    assert isinstance(message, AIMessage)
    assert message.content == outcome.message
    assert message.id == str(message_id)


def test_present_planner_result_requires_planner_outcome() -> None:
    with pytest.raises(RuntimeError, match="planner_outcome"):
        present_planner_result(
            make_state(),
            Runtime(context=make_context(None)),
        )

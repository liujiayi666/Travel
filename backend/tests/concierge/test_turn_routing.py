from typing import Any, Literal, cast

import pytest
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import RunnableLambda
from langgraph.runtime import Runtime
from pydantic import Field

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.planning import (
    TurnRouteDecision,
    analyze_turn,
    route_after_analysis,
)
from app.agents.concierge.state import ConciergeState
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


class RoutingChatModel(RecordingChatModel):
    decision: TurnRouteDecision = Field(default_factory=lambda: TurnRouteDecision(route="respond"))
    structured_inputs: list[tuple[BaseMessage, ...]] = Field(default_factory=list)
    structured_error: bool = False

    def with_structured_output(
        self,
        schema,
        **kwargs: Any,
    ) -> Any:
        del kwargs
        assert schema is TurnRouteDecision

        async def invoke(
            messages: list[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del invoke_kwargs
            self.structured_inputs.append(tuple(messages))
            if self.structured_error:
                raise RuntimeError("routing model failed")

            return {
                "raw": AIMessage(content=""),
                "parsed": self.decision,
                "parsing_error": None,
            }

        return RunnableLambda(invoke)


def make_context(model: RoutingChatModel) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
    )


def make_state(
    messages: list[BaseMessage] | None = None,
) -> ConciergeState:
    return {
        "messages": messages
        or [
            HumanMessage(
                id="user-route-1",
                content="帮我规划成都三天行程，预算五千。",
            )
        ]
    }


@pytest.mark.anyio
async def test_analyze_turn_routes_itinerary_request_to_plan() -> None:
    model = RoutingChatModel(
        decision=TurnRouteDecision(route="plan"),
    )

    result = await analyze_turn(
        make_state(),
        Runtime(context=make_context(model)),
    )

    assert result == {"route": "plan"}
    assert len(model.structured_inputs) == 1
    system_message, human_message = model.structured_inputs[0]
    assert system_message.type == "system"
    assert "do not answer" in str(system_message.content).lower()
    assert "成都三天" in str(human_message.content)


@pytest.mark.anyio
async def test_routing_prompt_includes_concrete_trip_request_without_planning_keyword() -> None:
    model = RoutingChatModel(
        decision=TurnRouteDecision(route="plan"),
    )
    content = "北京到云南两个人 3天包含往返住宿 一共预算1000"

    result = await analyze_turn(
        make_state([HumanMessage(content=content)]),
        Runtime(context=make_context(model)),
    )

    assert result == {"route": "plan"}
    system_prompt = str(model.structured_inputs[0][0].content)
    human_payload = str(model.structured_inputs[0][1].content)
    assert "feasibility or budget-exceeded question" in system_prompt
    assert "北京到云南两个人 3天包含往返住宿 一共预算1000" in system_prompt
    assert "does not explicitly say 'plan an itinerary'" in system_prompt
    assert content in human_payload


@pytest.mark.anyio
async def test_analyze_turn_includes_recent_history_for_follow_up_requests() -> None:
    model = RoutingChatModel(
        decision=TurnRouteDecision(route="plan"),
    )
    state = make_state(
        [
            HumanMessage(content="帮我规划成都三天行程。"),
            AIMessage(content="请告诉我预算和同行人数。"),
            HumanMessage(content="预算改成五千，两个人。"),
        ]
    )

    result = await analyze_turn(
        state,
        Runtime(context=make_context(model)),
    )

    assert result == {"route": "plan"}
    human_message = model.structured_inputs[0][1]
    assert "成都三天" in str(human_message.content)
    assert "预算改成五千" in str(human_message.content)


@pytest.mark.anyio
async def test_analyze_turn_routes_general_question_to_respond() -> None:
    model = RoutingChatModel(
        decision=TurnRouteDecision(route="respond"),
    )

    result = await analyze_turn(
        make_state([HumanMessage(content="成都晚上适合去哪里？")]),
        Runtime(context=make_context(model)),
    )

    assert result == {"route": "respond"}


@pytest.mark.anyio
async def test_analyze_turn_falls_back_to_respond_when_routing_fails() -> None:
    model = RoutingChatModel(structured_error=True)

    result = await analyze_turn(
        make_state(),
        Runtime(context=make_context(model)),
    )

    assert result == {"route": "respond"}


@pytest.mark.anyio
async def test_analyze_turn_skips_model_without_user_message() -> None:
    model = RoutingChatModel()
    state = make_state([AIMessage(content="上一轮回复")])

    result = await analyze_turn(
        state,
        Runtime(context=make_context(model)),
    )

    assert result == {"route": "respond"}
    assert model.structured_inputs == []


def test_route_after_analysis_reads_existing_route() -> None:
    def with_route(route: Literal["respond", "plan"]) -> ConciergeState:
        state = make_state()
        state["route"] = route
        return state

    assert route_after_analysis(with_route("respond")) == "respond"
    assert route_after_analysis(with_route("plan")) == "plan"


def test_route_after_analysis_fails_when_route_is_missing() -> None:
    with pytest.raises(RuntimeError, match="route"):
        route_after_analysis(cast(ConciergeState, {}))

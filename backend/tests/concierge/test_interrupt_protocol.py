from ag_ui.core import RunFinishedEvent
from langgraph.types import Interrupt as LangGraphInterrupt

from app.agents.concierge.interrupts import (
    build_interrupt_finish_event,
    to_agui_interrupt,
)
from app.agents.concierge.planner_adapter import BudgetDecision


def make_budget_interrupt() -> LangGraphInterrupt:
    return LangGraphInterrupt(
        id="interrupt-budget-1",
        value={
            "reason": "budget_conflict",
            "message": "当前方案估算 6200 CNY，超过预算 5000 CNY。",
            "budget": "5000",
            "currency": "CNY",
            "estimated_total": "6200",
            "over_by": "1200",
            "options": [
                {"action": "raise_budget", "new_budget": "6200"},
                {"action": "keep_budget"},
                {"action": "cancel"},
            ],
        },
        response_schema=BudgetDecision.model_json_schema(),
    )


def test_langgraph_interrupt_maps_to_agui_interrupt() -> None:
    interrupt = to_agui_interrupt(make_budget_interrupt())

    assert interrupt.id == "interrupt-budget-1"
    assert interrupt.reason == "budget_conflict"
    assert interrupt.message == "当前方案估算 6200 CNY，超过预算 5000 CNY。"
    assert interrupt.response_schema is not None
    assert interrupt.response_schema["type"] == "object"
    assert interrupt.metadata == {
        "budget": "5000",
        "currency": "CNY",
        "estimated_total": "6200",
        "over_by": "1200",
        "options": [
            {"action": "raise_budget", "new_budget": "6200"},
            {"action": "keep_budget"},
            {"action": "cancel"},
        ],
    }


def test_interrupt_finish_event_uses_structured_outcome() -> None:
    event = build_interrupt_finish_event(
        thread_id="conversation-1",
        run_id="run-1",
        interrupts=[make_budget_interrupt()],
    )

    assert isinstance(event, RunFinishedEvent)
    assert event.thread_id == "conversation-1"
    assert event.run_id == "run-1"
    assert event.outcome is not None
    assert event.outcome.type == "interrupt"
    assert len(event.outcome.interrupts) == 1
    assert event.outcome.interrupts[0].reason == "budget_conflict"

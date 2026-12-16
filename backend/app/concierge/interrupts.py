from collections.abc import Sequence
from typing import Any

from ag_ui.core import (
    Interrupt as AGUIInterrupt,
)
from ag_ui.core import (
    RunFinishedEvent,
    RunFinishedInterruptOutcome,
)
from langgraph.types import Interrupt as LangGraphInterrupt


def _string_or_none(value: object) -> str | None:
    if isinstance(value, str):
        return value
    return None


def to_agui_interrupt(
    interrupt: LangGraphInterrupt,
) -> AGUIInterrupt:
    raw = interrupt.value
    metadata: dict[str, Any] | None

    if isinstance(raw, dict):
        reason = _string_or_none(raw.get("reason")) or "langgraph:interrupt"
        message = _string_or_none(raw.get("message"))
        metadata = {
            str(key): value for key, value in raw.items() if key not in {"reason", "message"}
        }
    elif isinstance(raw, str):
        reason = "langgraph:interrupt"
        message = raw
        metadata = None
    else:
        reason = "langgraph:interrupt"
        message = str(raw) if raw is not None else None
        metadata = {"raw": raw}

    response_schema = (
        dict(interrupt.response_schema) if isinstance(interrupt.response_schema, dict) else None
    )

    return AGUIInterrupt(
        id=interrupt.id,
        reason=reason,
        message=message,
        response_schema=response_schema,
        metadata=metadata or None,
    )


def build_interrupt_finish_event(
    *,
    thread_id: str,
    run_id: str,
    interrupts: Sequence[LangGraphInterrupt],
) -> RunFinishedEvent:
    agui_interrupts = [to_agui_interrupt(interrupt) for interrupt in interrupts]

    if not agui_interrupts:
        raise ValueError("An interrupt finish event requires at least one interrupt")

    return RunFinishedEvent(
        thread_id=thread_id,
        run_id=run_id,
        outcome=RunFinishedInterruptOutcome(
            type="interrupt",
            interrupts=agui_interrupts,
        ),
    )

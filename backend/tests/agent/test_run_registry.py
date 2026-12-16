import asyncio

import pytest

from app.agents.run_registry import RunControl, RunRegistry


@pytest.mark.anyio
async def test_user_stop_cancels_the_registered_task_once() -> None:
    registry = RunRegistry()
    control = registry.register(
        RunControl(
            agent_run_id="run-1",
            conversation_id="conversation-1",
            user_id="user-1",
        )
    )
    task = asyncio.create_task(asyncio.Event().wait())
    control.bind_task(task)

    assert registry.request_cancel("run-1") is True
    assert registry.request_cancel("run-1") is True
    assert control.cancel_reason == "user_stop"

    with pytest.raises(asyncio.CancelledError):
        await task

    assert control.claim_cancellation() == "user_stop"
    assert control.claim_cancellation() is None
    registry.remove("run-1")
    assert registry.get("run-1") is None


@pytest.mark.anyio
async def test_finalizing_run_cannot_be_cancelled() -> None:
    registry = RunRegistry()
    control = registry.register(
        RunControl(
            agent_run_id="run-1",
            conversation_id="conversation-1",
            user_id="user-1",
        )
    )

    assert control.begin_finalization() is True
    assert registry.request_cancel("run-1") is False
    assert control.state == "finalizing"

    registry.remove("run-1")
    assert control.state == "terminal"

import asyncio
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

RunCancelReason = Literal["user_stop"]


class RunControlState(StrEnum):
    ACTIVE = "active"
    CANCEL_REQUESTED = "cancel_requested"
    FINALIZING = "finalizing"
    TERMINAL = "terminal"


@dataclass(slots=True)
class RunControl:
    agent_run_id: str
    conversation_id: str
    user_id: str
    state: RunControlState = RunControlState.ACTIVE
    cancel_reason: RunCancelReason | None = None
    task: asyncio.Task[Any] | None = None
    terminal: asyncio.Event | None = None

    def bind_task(self, task: asyncio.Task[Any]) -> None:
        self.task = task
        if self.state == RunControlState.CANCEL_REQUESTED:
            task.cancel()

    def request_cancel(self, reason: RunCancelReason = "user_stop") -> bool:
        if self.state in {RunControlState.FINALIZING, RunControlState.TERMINAL}:
            return False

        if self.state == RunControlState.ACTIVE:
            self.state = RunControlState.CANCEL_REQUESTED
            self.cancel_reason = reason
            if self.task is not None and not self.task.done():
                self.task.cancel()

        return True

    def claim_cancellation(self) -> RunCancelReason | None:
        if self.state != RunControlState.CANCEL_REQUESTED:
            return None

        self.state = RunControlState.FINALIZING
        return self.cancel_reason

    def begin_finalization(self) -> bool:
        if self.state != RunControlState.ACTIVE:
            return False

        self.state = RunControlState.FINALIZING
        return True

    def mark_terminal(self) -> None:
        self.state = RunControlState.TERMINAL
        self.task = None
        if self.terminal is not None:
            self.terminal.set()

    async def wait_terminal(self) -> None:
        if self.state == RunControlState.TERMINAL:
            return
        if self.terminal is None:
            self.terminal = asyncio.Event()
        await self.terminal.wait()


class RunRegistry:
    """Process-local registry for active agent runs."""

    def __init__(self) -> None:
        self._controls: dict[str, RunControl] = {}

    def register(self, control: RunControl) -> RunControl:
        if control.agent_run_id in self._controls:
            raise RuntimeError(f"Agent run is already registered: {control.agent_run_id}")
        self._controls[control.agent_run_id] = control
        return control

    def get(self, agent_run_id: str) -> RunControl | None:
        return self._controls.get(agent_run_id)

    def request_cancel(self, agent_run_id: str) -> bool:
        control = self.get(agent_run_id)
        return control.request_cancel() if control is not None else False

    def remove(self, agent_run_id: str) -> None:
        control = self._controls.pop(agent_run_id, None)
        if control is not None:
            control.mark_terminal()

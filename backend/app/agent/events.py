from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal
from uuid import UUID

from app.llm.contracts import LlmTextDelta


@dataclass(frozen=True, slots=True)
class ToolStartedEvent:
    step: int
    call_id: str
    tool_name: str


@dataclass(frozen=True, slots=True)
class ToolCompletedEvent:
    step: int
    call_id: str
    tool_name: str
    status: Literal["success", "error"]
    error_code: str | None
    duration_ms: int


@dataclass(frozen=True, slots=True)
class ToolFailedEvent:
    step: int
    call_id: str
    tool_name: str
    phase: Literal["validation", "execution"]
    error_code: str
    duration_ms: int


@dataclass(frozen=True, slots=True)
class AgentRunStartedEvent:
    run_id: UUID


type AgentEvent = ToolStartedEvent | ToolCompletedEvent | ToolFailedEvent

type AgentStreamEvent = AgentRunStartedEvent | AgentEvent | LlmTextDelta

type AgentStreamSink = Callable[
    [AgentStreamEvent],
    Awaitable[None],
]


async def publish_agent_stream_event(
    sink: AgentStreamSink | None,
    event: AgentStreamEvent,
) -> None:
    if sink is not None:
        await sink(event)

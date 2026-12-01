from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Literal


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


type AgentEvent = ToolStartedEvent | ToolCompletedEvent | ToolFailedEvent

type AgentEventSink = Callable[
    [AgentEvent], Awaitable[None]
]  # 可执行的方法 参数是[AgentEvent] 返回值是Awaitable[None]


async def publish_agent_event(
    sink: AgentEventSink | None,
    event: AgentEvent,
) -> None:
    if sink is not None:
        await sink(event)

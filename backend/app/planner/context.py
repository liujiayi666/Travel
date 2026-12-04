from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.agent.trace import AgentRunTrace
from app.llm.contracts import LlmMessage, LlmProvider


@dataclass(frozen=True, slots=True)
class PlannerContext:
    provider: LlmProvider
    current_time: datetime
    timezone: str
    trace: AgentRunTrace
    history: tuple[LlmMessage, ...] = ()

    def __post_init__(self) -> None:
        if (
            not isinstance(getattr(self.provider, "model", None), str)
            or not callable(getattr(self.provider, "complete", None))
            or not callable(getattr(self.provider, "stream", None))
        ):
            raise TypeError("provider must implement the LlmProvider contract")

        if self.current_time.tzinfo is None:
            raise ValueError("current_time must be timezone-aware")

        try:
            ZoneInfo(self.timezone)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Invalid timezone: {self.timezone}") from exc

        if any(message.role == "system" for message in self.history):
            raise ValueError("Conversation history must not contain system messages")

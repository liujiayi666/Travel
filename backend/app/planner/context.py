from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from app.agent.errors import AgentTokenBudgetExceededError
from app.agent.trace import AgentRunTrace
from app.llm.contracts import LlmMessage, LlmProvider, LlmUsage
from app.planner.config import PlannerSettings


@dataclass(frozen=True, slots=True)
class PlannerContext:
    provider: LlmProvider
    current_time: datetime
    timezone: str
    trace: AgentRunTrace
    planner_settings: PlannerSettings
    history: tuple[LlmMessage, ...] = ()
    max_total_tokens: int = 30_000

    def __post_init__(self) -> None:
        if (
            not isinstance(getattr(self.provider, "model", None), str)
            or not callable(getattr(self.provider, "complete", None))
            or not callable(getattr(self.provider, "stream", None))
        ):
            raise TypeError("provider must implement the LlmProvider contract")

        if not isinstance(self.planner_settings, PlannerSettings):
            raise TypeError("planner_settings must be PlannerSettings")
        if self.max_total_tokens < 1:
            raise ValueError("max_total_tokens must be at least 1")
        provider_max_output_tokens = getattr(self.provider, "max_tokens", None)
        if isinstance(provider_max_output_tokens, int):
            self.planner_settings.validate_provider_output_limit(provider_max_output_tokens)
        if self.current_time.tzinfo is None:
            raise ValueError("current_time must be timezone-aware")

        try:
            ZoneInfo(self.timezone)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Invalid timezone: {self.timezone}") from exc

        if any(message.role == "system" for message in self.history):
            raise ValueError("Conversation history must not contain system messages")

    def record_model_response(self, *, node: str, usage: LlmUsage) -> int:
        step = self.trace.record_model_response(node=node, usage=usage)
        if self.trace.usage.total_tokens > self.max_total_tokens:
            raise AgentTokenBudgetExceededError(
                max_total_tokens=self.max_total_tokens,
                input_tokens=self.trace.usage.input_tokens,
                output_tokens=self.trace.usage.output_tokens,
                steps=step,
            )
        return step

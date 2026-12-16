import uuid
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import BaseMessage
from langchain_core.messages.ai import UsageMetadata

from app.agents.errors import AgentTokenBudgetExceededError
from app.agents.planner.config import PlannerSettings
from app.agents.trace import AgentRunTrace
from app.llm_langchain.factory import LangChainProvider
from app.llm_langchain.usage import LlmUsage


@dataclass(frozen=True, slots=True)
class PlannerContext:
    chat_model: BaseChatModel
    langchain_provider: LangChainProvider
    current_time: datetime
    timezone: str
    trace: AgentRunTrace
    planner_settings: PlannerSettings
    user_id: uuid.UUID
    max_context_chars: int = 16_000
    max_output_tokens: int = 8192
    history: tuple[BaseMessage, ...] = ()
    max_total_tokens: int = 30_000

    def __post_init__(self) -> None:
        if not callable(getattr(self.chat_model, "with_structured_output", None)):
            raise TypeError("chat_model must implement LangChain structured output")

        if not isinstance(self.planner_settings, PlannerSettings):
            raise TypeError("planner_settings must be PlannerSettings")
        if self.max_context_chars < 1 or self.max_output_tokens < 256:
            raise ValueError("Planner context limits are invalid")
        if self.max_total_tokens < 1:
            raise ValueError("max_total_tokens must be at least 1")

        if self.current_time.tzinfo is None:
            raise ValueError("current_time must be timezone-aware")

        try:
            ZoneInfo(self.timezone)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Invalid timezone: {self.timezone}") from exc

        if any(message.type == "system" for message in self.history):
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

    def record_langchain_response(
        self,
        *,
        node: str,
        usage: UsageMetadata,
    ) -> int:
        input_tokens = usage.get("input_tokens")
        output_tokens = usage.get("output_tokens")
        if not isinstance(input_tokens, int) or not isinstance(output_tokens, int):
            raise TypeError("LangChain response contains invalid usage metadata")

        return self.record_model_response(
            node=node,
            usage=LlmUsage(
                input_tokens=input_tokens,
                output_tokens=output_tokens,
            ),
        )

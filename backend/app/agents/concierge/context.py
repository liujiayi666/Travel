import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

from app.agents.concierge.planner_adapter import PlannerRunner
from app.tools.places import PlacesProvider
from app.tools.weather import WeatherProvider

DEFAULT_SYSTEM_PROMPT = (
    "You are a thoughtful travel concierge. Use the conversation history to give "
    "specific, practical destination advice. Ask a concise follow-up question when "
    "an important preference or constraint is still unclear. For international "
    "locations, convert well-known Chinese place names to canonical local or English "
    "names before using location tools. Never silently choose among locations in "
    "different countries; ask the user to clarify when needed."
)


@dataclass(frozen=True, slots=True)
class ConciergeContext:
    chat_model: BaseChatModel
    user_id: uuid.UUID
    assistant_message_id: uuid.UUID | None = None
    memory_extraction_enabled: bool = True
    memory_retrieval_enabled: bool = True
    context_compression_enabled: bool = True
    context_max_messages: int = 20
    context_keep_messages: int = 8
    structured_output_method: Literal[
        "json_schema",
        "function_calling",
    ] = "json_schema"
    structured_output_strict: bool | None = None
    tools: tuple[BaseTool, ...] = ()
    places_provider: PlacesProvider | None = None
    weather_provider: WeatherProvider | None = None
    current_time: datetime | None = None
    timezone: str = "UTC"
    system_prompt: str = DEFAULT_SYSTEM_PROMPT
    max_agent_model_calls: int = 6
    max_agent_tool_calls: int = 4
    planner_runner: PlannerRunner | None = None
    max_budget_conflict_resolutions: int = 0

    def __post_init__(self) -> None:
        if not self.system_prompt.strip():
            raise ValueError("system_prompt must be a non-empty string")
        if self.context_keep_messages < 2:
            raise ValueError("context_keep_messages must be at least 2")
        if self.context_max_messages <= self.context_keep_messages:
            raise ValueError("context_max_messages must be greater than context_keep_messages")
        if self.max_agent_model_calls < 1:
            raise ValueError("max_agent_model_calls must be at least 1")
        if self.max_agent_tool_calls < 1:
            raise ValueError("max_agent_tool_calls must be at least 1")
        if self.tools and self.max_agent_model_calls < 2:
            raise ValueError("max_agent_model_calls must be at least 2 when tools are enabled")
        if self.max_budget_conflict_resolutions < 0:
            raise ValueError("max_budget_conflict_resolutions must be at least 0")

        try:
            ZoneInfo(self.timezone)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"unknown timezone: {self.timezone}") from exc
        if self.current_time is not None and self.current_time.tzinfo is None:
            raise ValueError("current_time must be timezone-aware")

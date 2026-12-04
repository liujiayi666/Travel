from dataclasses import dataclass
from datetime import datetime
from typing import Annotated
from zoneinfo import ZoneInfo

from pydantic import GetPydanticSchema
from pydantic_core import core_schema

from app.agent.trace import AgentRunTrace
from app.llm.contracts import LlmMessage, LlmProvider


def _provider_core_schema(source_type: object, handler: object) -> core_schema.CoreSchema:
    return core_schema.any_schema()


def _provider_json_schema(
    schema: core_schema.CoreSchema,
    handler: object,
) -> dict[str, str]:
    return {"title": "LlmProvider", "type": "object"}


type LlmProviderDependency = Annotated[
    LlmProvider,
    GetPydanticSchema(
        _provider_core_schema,
        get_pydantic_json_schema=_provider_json_schema,
    ),
]


@dataclass(frozen=True, slots=True)
class PlannerContext:
    provider: LlmProviderDependency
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

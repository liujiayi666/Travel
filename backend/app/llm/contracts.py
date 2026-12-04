from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.agent.contracts import ToolCall, ToolDefinition, ToolResult

type LlmTextRole = Literal["system", "user", "assistant"]
type LlmToolChoice = Literal["auto", "required"]


class LlmUsage(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)
    input_tokens: int = Field(ge=0)
    output_tokens: int = Field(ge=0)

    @property
    def total_tokens(self) -> int:
        return self.input_tokens + self.output_tokens


@dataclass(frozen=True)
class LlmPricing:
    input_usd_per_million: Decimal
    output_usd_per_million: Decimal

    def estimate_cost(self, usage: LlmUsage) -> Decimal:
        million = Decimal(1000000)
        return (
            Decimal(usage.input_tokens) * self.input_usd_per_million
            + Decimal(usage.output_tokens) * self.output_usd_per_million
        ) / million


class LlmMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: LlmTextRole
    content: str = Field(min_length=1)


class LlmAssistantMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["assistant"] = "assistant"
    content: str = Field(min_length=1)


class LlmToolCallsMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["assistant"] = "assistant"
    tool_calls: tuple[ToolCall, ...] = Field(min_length=1)


class LlmToolResultMessage(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["tool"] = "tool"
    tool_result: ToolResult


LlmContextMessage = LlmMessage | LlmToolResultMessage | LlmToolCallsMessage


@dataclass(frozen=True)
class LlmRequest:
    messages: Sequence[LlmContextMessage]
    tools: tuple[ToolDefinition, ...] = ()
    tool_choice: LlmToolChoice = "auto"
    temperature: float | None = None
    max_output_tokens: int | None = None

    def __post_init__(self) -> None:
        if self.tool_choice == "required" and not self.tools:
            raise ValueError("required tool choice requires at least one tool")
        if self.temperature is not None and not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")
        if self.max_output_tokens is not None and self.max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be positive")


class LlmResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: LlmAssistantMessage | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    usage: LlmUsage

    @model_validator(mode="after")
    def require_exactly_one_outcome(self) -> Self:
        has_message = self.message is not None
        has_tools = bool(self.tool_calls)

        if has_message == has_tools:
            raise ValueError("response must contain exactly one of message or tool_calls")
        return self


@dataclass(frozen=True)
class LlmTextDelta:
    text: str


@dataclass(frozen=True)
class LlmModelResponseCompleted:
    response: LlmResponse


type LlmStreamEvent = LlmTextDelta | LlmModelResponseCompleted


class LlmProvider(Protocol):
    model: str

    async def complete(self, request: LlmRequest) -> LlmResponse: ...
    def stream(self, request: LlmRequest) -> AsyncGenerator[LlmStreamEvent, None]: ...

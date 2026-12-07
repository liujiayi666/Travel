import json
from collections.abc import AsyncGenerator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Literal, Protocol, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.agent.contracts import ToolCall, ToolDefinition, ToolResult

type LlmTextRole = Literal["system", "user", "assistant"]
type LlmToolChoice = Literal["auto", "required"]


class LlmStructuredOutputSpec(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(
        min_length=1,
        max_length=64,
        pattern=r"^[a-z][a-z0-9_]*$",
    )
    description: str | None = Field(default=None, max_length=1000)
    json_schema: dict[str, Any]

    @model_validator(mode="after")
    def require_object_schema(self) -> Self:
        if self.json_schema.get("type") != "object":
            raise ValueError("structured output schema must have an object root")
        return self


class LlmStructuredOutputResult(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str = Field(min_length=1, max_length=64)
    data: dict[str, Any]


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


class LlmReasoningItem(BaseModel):
    """
    Provider-owned continuation data.

    这类 Item 只允许在同一个 Run 内原样回传，不展示、不持久化。
    """

    model_config = ConfigDict(extra="forbid", frozen=True)

    provider: str = Field(min_length=1, max_length=32)
    payload: dict[str, Any]


LlmContextItem = LlmMessage | LlmToolCallsMessage | LlmToolResultMessage | LlmReasoningItem

# 兼容旧代码；后续迁移完成后可以删除这个别名。
LlmContextMessage = LlmContextItem


@dataclass(frozen=True)
class LlmRequest:
    items: Sequence[LlmContextItem]
    tools: tuple[ToolDefinition, ...] = ()
    structured_output: LlmStructuredOutputSpec | None = None
    tool_choice: LlmToolChoice = "auto"
    temperature: float | None = None
    max_output_tokens: int | None = None

    def __post_init__(self) -> None:
        if not self.items:
            raise ValueError("language model request requires at least one item")

        if self.structured_output is not None and self.tools:
            raise ValueError("structured output and tools must not be used together")

        if self.tool_choice == "required" and not self.tools:
            raise ValueError("required tool choice requires at least one tool")

        if self.temperature is not None and not 0 <= self.temperature <= 2:
            raise ValueError("temperature must be between 0 and 2")

        if self.max_output_tokens is not None and self.max_output_tokens <= 0:
            raise ValueError("max_output_tokens must be positive")

        issued_call_ids: set[str] = set()

        for item in self.items:
            if isinstance(item, LlmToolCallsMessage):
                issued_call_ids.update(call.id for call in item.tool_calls)

            if isinstance(item, LlmToolResultMessage):
                call_id = item.tool_result.call_id
                if call_id not in issued_call_ids:
                    raise ValueError(f"tool result {call_id} has no matching function call item")


class LlmResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: LlmAssistantMessage | None = None
    tool_calls: tuple[ToolCall, ...] = ()
    structured_output: LlmStructuredOutputResult | None = None
    output_items: tuple[LlmContextItem, ...] = ()
    usage: LlmUsage

    @model_validator(mode="after")
    def require_exactly_one_outcome(self) -> Self:
        outcomes = (
            self.message is not None,
            bool(self.tool_calls),
            self.structured_output is not None,
        )

        if sum(outcomes) != 1:
            raise ValueError(
                "response must contain exactly one of message, tool_calls, or structured_output"
            )

        if not self.output_items:
            if self.message is not None:
                self.output_items = (
                    LlmMessage(
                        role="assistant",
                        content=self.message.content,
                    ),
                )
            elif self.structured_output is not None:
                self.output_items = (
                    LlmMessage(
                        role="assistant",
                        content=json.dumps(
                            self.structured_output.data,
                            ensure_ascii=False,
                        ),
                    ),
                )
            else:
                self.output_items = (LlmToolCallsMessage(tool_calls=self.tool_calls),)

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

    def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmStreamEvent, None]: ...

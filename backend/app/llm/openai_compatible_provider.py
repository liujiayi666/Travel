import json
from collections.abc import AsyncGenerator
from dataclasses import dataclass
from typing import Any, cast

from openai import APIError, APITimeoutError, AsyncOpenAI
from openai.types import CompletionUsage
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam
from pydantic import ValidationError

from app.agent.contracts import ToolCall, ToolDefinition
from app.llm.contracts import (
    LlmAssistantMessage,
    LlmContextItem,
    LlmMessage,
    LlmModelResponseCompleted,
    LlmReasoningItem,
    LlmRequest,
    LlmResponse,
    LlmStreamEvent,
    LlmStructuredOutputResult,
    LlmTextDelta,
    LlmToolCallsMessage,
    LlmToolResultMessage,
    LlmUsage,
)
from app.llm.errors import (
    LlmInvalidRequestError,
    LlmOutputTruncatedError,
    LlmProviderError,
    LlmTimeoutError,
)
from app.llm.structured_schema import to_strict_json_schema


class OpenAICompatibleProvider:
    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        max_tokens: int,
        *,
        reconcile_output_tokens_with_total: bool = False,
    ) -> None:
        self._client = client
        self.model = model
        self.max_tokens = max_tokens
        self._reconcile_output_tokens_with_total = reconcile_output_tokens_with_total

    async def complete(self, request: LlmRequest) -> LlmResponse:
        if not request.items:
            raise LlmInvalidRequestError("Language model request has no items")
        messages = _prepare_messages(request)
        arguments: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self._resolve_max_tokens(request),
        }
        if request.structured_output is not None:
            arguments["response_format"] = {"type": "json_object"}
        elif request.tools:
            arguments["tools"] = [to_sdk_tool(tool) for tool in request.tools]
            arguments["tool_choice"] = request.tool_choice
        if request.temperature is not None:
            arguments["temperature"] = request.temperature

        try:
            completion = await self._client.chat.completions.create(**arguments)
        except APITimeoutError as exc:
            raise LlmTimeoutError("Language model request timed out") from exc
        except APIError as exc:
            raise LlmProviderError("Language model request failed") from exc
        if not completion.choices:
            raise LlmProviderError("Language model returned no choices")
        usage = to_llm_usage(
            completion.usage,
            reconcile_output_tokens_with_total=self._reconcile_output_tokens_with_total,
        )
        if getattr(completion.choices[0], "finish_reason", None) == "length":
            raise LlmOutputTruncatedError(
                "Language model output was truncated",
                usage=usage,
            )
        content = completion.choices[0].message.content
        upstream_message = completion.choices[0].message
        upstream_tool_calls = getattr(upstream_message, "tool_calls", None) or []
        if upstream_tool_calls:
            if request.structured_output is not None:
                raise LlmProviderError("Expected structured output but received tool calls")
            tool_calls = tuple(
                to_application_tool_call(upstream_call) for upstream_call in upstream_tool_calls
            )
            return LlmResponse(
                tool_calls=tool_calls,
                output_items=(LlmToolCallsMessage(tool_calls=tool_calls),),
                usage=usage,
            )

        if content is None or not content.strip():
            raise LlmProviderError("Language model returned no text")
        if request.structured_output is not None:
            return LlmResponse(
                structured_output=_parse_structured_content(
                    content,
                    request,
                ),
                output_items=(LlmMessage(role="assistant", content=content),),
                usage=usage,
            )
        return LlmResponse(
            message=LlmAssistantMessage(role="assistant", content=content),
            output_items=(LlmMessage(role="assistant", content=content),),
            usage=usage,
        )

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmStreamEvent, None]:
        if not request.items:
            raise LlmInvalidRequestError("Language model request has no items")

        messages = _prepare_messages(request)
        arguments: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self._resolve_max_tokens(request),
            "stream": True,
            "stream_options": {"include_usage": True},
        }
        if request.structured_output is not None:
            arguments["response_format"] = {"type": "json_object"}
        elif request.tools:
            arguments["tools"] = [to_sdk_tool(tool) for tool in request.tools]
            arguments["tool_choice"] = request.tool_choice
        if request.temperature is not None:
            arguments["temperature"] = request.temperature

        upstream_stream = None
        text_parts: list[str] = []
        usage: LlmUsage | None = None
        finish_reason: str | None = None
        tool_call_accumulators: dict[
            int | str,
            _ToolCallAccumulator,
        ] = {}

        try:
            upstream_stream = await self._client.chat.completions.create(**arguments)

            async for chunk in upstream_stream:
                if chunk.usage is not None:
                    usage = to_llm_usage(
                        chunk.usage,
                        reconcile_output_tokens_with_total=(
                            self._reconcile_output_tokens_with_total
                        ),
                    )

                if not chunk.choices:
                    continue

                finish_reason = getattr(
                    chunk.choices[0],
                    "finish_reason",
                    finish_reason,
                )
                delta = chunk.choices[0].delta
                content = delta.content
                if content:
                    text_parts.append(content)
                    if request.structured_output is None:
                        yield LlmTextDelta(text=content)

                for upstream_call in getattr(delta, "tool_calls", None) or []:
                    index = getattr(
                        upstream_call,
                        "index",
                        None,
                    )
                    call_id = getattr(upstream_call, "id", None)

                    if isinstance(index, int):
                        accumulator_key: int | str = index
                    elif isinstance(call_id, str) and call_id:
                        accumulator_key = call_id
                    elif len(tool_call_accumulators) == 1:
                        accumulator_key = next(iter(tool_call_accumulators))
                    else:
                        raise LlmProviderError("Streamed tool call has no index or call ID")

                    accumulator = tool_call_accumulators.setdefault(
                        accumulator_key,
                        _ToolCallAccumulator(),
                    )
                    accumulator.append_fragment(upstream_call)

            if usage is None:
                raise LlmProviderError("Language model stream returned no usage")
            if finish_reason == "length":
                raise LlmOutputTruncatedError(
                    "Language model output was truncated",
                    usage=usage,
                )

            if tool_call_accumulators:
                if request.structured_output is not None:
                    raise LlmProviderError("Expected structured output but received tool calls")
                if text_parts:
                    raise LlmProviderError(
                        "Language model stream returned both text and tool calls"
                    )

                if all(isinstance(key, int) for key in tool_call_accumulators):
                    ordered_accumulators = [
                        tool_call_accumulators[key] for key in sorted(tool_call_accumulators)
                    ]
                else:
                    ordered_accumulators = list(tool_call_accumulators.values())

                tool_calls = tuple(
                    accumulator.to_tool_call() for accumulator in ordered_accumulators
                )
                yield LlmModelResponseCompleted(
                    response=LlmResponse(
                        tool_calls=tool_calls,
                        output_items=(LlmToolCallsMessage(tool_calls=tool_calls),),
                        usage=usage,
                    )
                )
                return

            if not text_parts:
                raise LlmProviderError("Language model returned no text or tool calls")

            content = "".join(text_parts)
            if request.structured_output is not None:
                yield LlmModelResponseCompleted(
                    response=LlmResponse(
                        structured_output=_parse_structured_content(
                            content,
                            request,
                        ),
                        output_items=(LlmMessage(role="assistant", content=content),),
                        usage=usage,
                    )
                )
                return

            yield LlmModelResponseCompleted(
                response=LlmResponse(
                    message=LlmAssistantMessage(
                        role="assistant",
                        content=content,
                    ),
                    output_items=(
                        LlmMessage(
                            role="assistant",
                            content=content,
                        ),
                    ),
                    usage=usage,
                )
            )

        except APITimeoutError as exc:
            raise LlmTimeoutError("Language model request timed out") from exc
        except APIError as exc:
            raise LlmProviderError("Language model request failed") from exc
        finally:
            if upstream_stream is not None:
                await upstream_stream.close()

    def _resolve_max_tokens(self, request: LlmRequest) -> int:
        if request.max_output_tokens is None:
            return self.max_tokens
        if request.max_output_tokens > self.max_tokens:
            raise LlmInvalidRequestError("Requested max_output_tokens exceeds the provider limit")
        return request.max_output_tokens


def to_sdk_message(item: LlmContextItem) -> ChatCompletionMessageParam:
    if isinstance(item, LlmReasoningItem):
        raise LlmInvalidRequestError(
            "Chat Completions provider cannot replay provider reasoning items"
        )

    if isinstance(item, LlmToolCallsMessage):
        return cast(
            ChatCompletionMessageParam,
            {
                "role": "assistant",
                "content": None,
                "tool_calls": to_sdk_tool_calls(item.tool_calls),
            },
        )

    if isinstance(item, LlmToolResultMessage):
        result = item.tool_result

        return cast(
            ChatCompletionMessageParam,
            {
                "role": "tool",
                "tool_call_id": result.call_id,
                "content": json.dumps(
                    result.model_dump(mode="json", exclude_none=True),
                    ensure_ascii=False,
                ),
            },
        )

    assert isinstance(item, LlmMessage)
    if item.role not in ("system", "user", "assistant"):
        raise LlmInvalidRequestError(f"Unsupported message role: {item.role}")

    return cast(
        ChatCompletionMessageParam,
        {
            "role": item.role,
            "content": item.content,
        },
    )


def _prepare_messages(request: LlmRequest) -> list[ChatCompletionMessageParam]:
    messages = [to_sdk_message(item) for item in request.items]
    if request.structured_output is None:
        return messages

    schema = json.dumps(
        to_strict_json_schema(request.structured_output.json_schema),
        ensure_ascii=False,
        separators=(",", ":"),
    )
    instruction = cast(
        ChatCompletionMessageParam,
        {
            "role": "system",
            "content": (
                "Return only one valid JSON object and no Markdown. "
                "It must match this JSON Schema:\n"
                f"{schema}"
            ),
        },
    )
    insert_at = 1 if messages and messages[0].get("role") == "system" else 0
    messages.insert(insert_at, instruction)
    return messages


def _parse_structured_content(
    content: str,
    request: LlmRequest,
) -> LlmStructuredOutputResult:
    structured_output = request.structured_output
    if structured_output is None:
        raise LlmInvalidRequestError("Structured output specification is required")

    try:
        data = json.loads(content)
    except json.JSONDecodeError as exc:
        raise LlmProviderError(
            "Language model returned invalid JSON for structured output"
        ) from exc

    if not isinstance(data, dict):
        raise LlmProviderError("Structured output must be a JSON object")

    return LlmStructuredOutputResult(
        name=structured_output.name,
        data=data,
    )


def to_sdk_tool(tool: ToolDefinition) -> ChatCompletionToolParam:
    function: dict[str, Any] = {
        "name": tool.name,
        "description": tool.description,
        "parameters": (to_strict_json_schema(tool.parameters) if tool.strict else tool.parameters),
    }
    if tool.strict:
        function["strict"] = True

    return cast(
        ChatCompletionToolParam,
        {
            "type": "function",
            "function": function,
        },
    )


def to_sdk_tool_calls(
    tool_calls: tuple[ToolCall, ...],
) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []

    for call in tool_calls:
        tool_call: dict[str, Any] = {
            "id": call.id,
            "type": "function",
            "function": {
                "name": call.name,
                "arguments": json.dumps(
                    call.arguments,
                    ensure_ascii=False,
                ),
            },
        }

        if call.provider_metadata is not None:
            tool_call["extra_content"] = call.provider_metadata

        converted.append(tool_call)

    return converted


def to_provider_metadata(upstream_call: Any) -> dict[str, Any] | None:
    extra_content = getattr(upstream_call, "extra_content", None)
    if extra_content is None:
        model_extra = getattr(upstream_call, "model_extra", None)
        if isinstance(model_extra, dict):
            extra_content = model_extra.get("extra_content")
    if extra_content is None:
        return None
    if not isinstance(extra_content, dict):
        raise TypeError("Provider tool metadata must be a JSON object")
    return extra_content


def to_llm_usage(
    upstream_usage: CompletionUsage | None,
    *,
    reconcile_output_tokens_with_total: bool = False,
) -> LlmUsage:
    if upstream_usage is None:
        raise LlmProviderError("Language model returned no usage")

    try:
        output_tokens = upstream_usage.completion_tokens
        if reconcile_output_tokens_with_total:
            total_tokens = getattr(upstream_usage, "total_tokens", None)
            if total_tokens is not None:
                output_tokens = max(
                    output_tokens,
                    total_tokens - upstream_usage.prompt_tokens,
                )
        return LlmUsage(
            input_tokens=upstream_usage.prompt_tokens,
            output_tokens=output_tokens,
        )
    except (AttributeError, TypeError, ValidationError):
        raise LlmProviderError("Language model returned invalid usage")


def to_application_tool_call(upstream_call: Any) -> ToolCall:
    if upstream_call.type != "function":
        raise LlmProviderError("Unsupported tool call type")

    try:
        parsed_arguments = json.loads(upstream_call.function.arguments)
        if not isinstance(parsed_arguments, dict):
            raise TypeError("Tool arguments must be a JSON object")

        return ToolCall(
            id=upstream_call.id,
            name=upstream_call.function.name,
            arguments=parsed_arguments,
            provider_metadata=to_provider_metadata(upstream_call),
        )
    except (json.JSONDecodeError, TypeError, ValueError, ValidationError) as exc:
        raise LlmProviderError("Language model returned an invalid tool call") from exc


@dataclass
class _ToolCallAccumulator:
    call_id: str = ""
    name: str = ""
    arguments: str = ""
    provider_metadata: dict[str, Any] | None = None

    def append_fragment(self, upstream_call: Any) -> None:
        call_type = getattr(upstream_call, "type", None)
        if call_type not in (None, "function"):
            raise LlmProviderError("Unsupported streamed tool call type")

        call_id = getattr(upstream_call, "id", None)
        function = getattr(upstream_call, "function", None)
        name = getattr(function, "name", None)
        arguments = getattr(function, "arguments", None)

        for fragment, field_name in (
            (call_id, "id"),
            (name, "name"),
            (arguments, "arguments"),
        ):
            if fragment is not None and not isinstance(fragment, str):
                raise LlmProviderError(f"Invalid streamed tool call {field_name}")

        if call_id:
            self.call_id += call_id
        if name:
            self.name += name
        if arguments:
            self.arguments += arguments

        try:
            metadata = to_provider_metadata(upstream_call)
        except TypeError as exc:
            raise LlmProviderError(
                "Language model returned invalid streamed tool metadata"
            ) from exc
        if metadata is not None:
            self.provider_metadata = {
                **(self.provider_metadata or {}),
                **metadata,
            }

    def to_tool_call(self) -> ToolCall:
        if not self.call_id or not self.name:
            raise LlmProviderError("Incomplete streamed tool call")

        try:
            parsed_arguments = json.loads(self.arguments)
        except json.JSONDecodeError as exc:
            raise LlmProviderError(
                "Language model returned invalid streamed tool arguments"
            ) from exc

        if not isinstance(parsed_arguments, dict):
            raise LlmProviderError("Streamed tool arguments must be a JSON object")

        try:
            return ToolCall(
                id=self.call_id,
                name=self.name,
                arguments=parsed_arguments,
                provider_metadata=self.provider_metadata,
            )
        except ValidationError as exc:
            raise LlmProviderError("Language model returned invalid streamed tool call") from exc

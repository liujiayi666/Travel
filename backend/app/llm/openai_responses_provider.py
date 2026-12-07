import json
from collections.abc import AsyncGenerator, Sequence
from typing import Any

from openai import APIError, APITimeoutError, AsyncOpenAI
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
    LlmStructuredOutputSpec,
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


class OpenAIResponsesProvider:
    def __init__(
        self,
        client: AsyncOpenAI,
        model: str,
        max_tokens: int,
    ) -> None:
        self._client = client
        self.model = model
        self.max_tokens = max_tokens

    async def complete(self, request: LlmRequest) -> LlmResponse:
        arguments = self._build_arguments(request, stream=False)

        try:
            response = await self._client.responses.create(**arguments)
        except APITimeoutError as exc:
            raise LlmTimeoutError("Language model request timed out") from exc
        except APIError as exc:
            raise LlmProviderError("Language model request failed") from exc

        try:
            return _parse_response(
                response,
                structured_output=request.structured_output,
            )
        except (LlmProviderError, LlmOutputTruncatedError):
            raise
        except (AttributeError, TypeError, ValueError, ValidationError) as exc:
            raise LlmProviderError("Language model returned an invalid response") from exc

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmStreamEvent, None]:
        arguments = self._build_arguments(request, stream=True)

        upstream_stream = None
        completed_response: LlmResponse | None = None
        output_phases: dict[int, str | None] = {}

        try:
            upstream_stream = await self._client.responses.create(**arguments)

            async for event in upstream_stream:
                if completed_response is not None:
                    raise LlmProviderError(
                        "Language model emitted an event after response completion"
                    )

                event_type = _field(event, "type")

                if event_type == "response.output_item.added":
                    output_index = _field(event, "output_index")
                    item = _field(event, "item")

                    if isinstance(output_index, int) and _field(item, "type") == "message":
                        phase = _field(item, "phase")
                        output_phases[output_index] = phase if isinstance(phase, str) else None
                    continue

                if event_type == "response.output_text.delta":
                    output_index = _field(event, "output_index")
                    delta = _field(event, "delta")

                    if not isinstance(output_index, int):
                        raise LlmProviderError("Responses text delta has no output index")

                    if not isinstance(delta, str):
                        raise LlmProviderError("Responses text delta contains invalid text")

                    if (
                        request.structured_output is None
                        and output_phases.get(output_index) != "commentary"
                        and delta
                    ):
                        yield LlmTextDelta(text=delta)
                    continue

                if event_type == "response.refusal.delta":
                    delta = _field(event, "delta")
                    if not isinstance(delta, str):
                        raise LlmProviderError("Responses refusal delta contains invalid text")
                    if request.structured_output is None and delta:
                        yield LlmTextDelta(text=delta)
                    continue

                if event_type == "response.completed":
                    completed_response = _parse_response(
                        _field(event, "response"),
                        structured_output=request.structured_output,
                    )
                    continue

                if event_type == "response.incomplete":
                    _raise_incomplete_response(_field(event, "response"))

                if event_type == "response.failed":
                    raising_response = _field(event, "response")
                    if raising_response is not None:
                        _raise_incomplete_response(raising_response)
                    raise LlmProviderError("Language model response failed")

                if event_type == "error":
                    raise LlmProviderError("Language model stream returned an error")

            if completed_response is None:
                raise LlmProviderError("Language model stream ended without a completed response")

            yield LlmModelResponseCompleted(response=completed_response)

        except APITimeoutError as exc:
            raise LlmTimeoutError("Language model request timed out") from exc
        except APIError as exc:
            raise LlmProviderError("Language model request failed") from exc
        except (AttributeError, TypeError, ValueError, ValidationError) as exc:
            raise LlmProviderError("Language model returned an invalid response") from exc
        finally:
            if upstream_stream is not None:
                await upstream_stream.close()

    def _build_arguments(
        self,
        request: LlmRequest,
        *,
        stream: bool,
    ) -> dict[str, Any]:
        arguments: dict[str, Any] = {
            "model": self.model,
            "input": to_sdk_input_items(request.items),
            "max_output_tokens": self._resolve_max_tokens(request),
            "store": False,
            "include": ["reasoning.encrypted_content"],
            "stream": stream,
        }

        if request.structured_output is not None:
            text_format: dict[str, Any] = {
                "type": "json_schema",
                "name": request.structured_output.name,
                "schema": to_strict_json_schema(request.structured_output.json_schema),
                "strict": True,
            }
            if request.structured_output.description is not None:
                text_format["description"] = request.structured_output.description

            arguments["text"] = {"format": text_format}
        elif request.tools:
            arguments["tools"] = [to_sdk_tool(tool) for tool in request.tools]
            arguments["tool_choice"] = request.tool_choice

        if request.temperature is not None:
            arguments["temperature"] = request.temperature

        return arguments

    def _resolve_max_tokens(self, request: LlmRequest) -> int:
        if request.max_output_tokens is None:
            return self.max_tokens

        if request.max_output_tokens > self.max_tokens:
            raise LlmInvalidRequestError("Requested max_output_tokens exceeds the provider limit")

        return request.max_output_tokens


def to_sdk_input_items(
    items: Sequence[LlmContextItem],
) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = []

    for item in items:
        if isinstance(item, LlmMessage):
            converted.append(
                {
                    "role": "developer" if item.role == "system" else item.role,
                    "content": item.content,
                }
            )
            continue

        if isinstance(item, LlmToolCallsMessage):
            converted.extend(to_sdk_function_call(call) for call in item.tool_calls)
            continue

        if isinstance(item, LlmToolResultMessage):
            result = item.tool_result
            converted.append(
                {
                    "type": "function_call_output",
                    "call_id": result.call_id,
                    "output": json.dumps(
                        result.model_dump(mode="json", exclude_none=True),
                        ensure_ascii=False,
                    ),
                }
            )
            continue

        if isinstance(item, LlmReasoningItem):
            if item.provider != "openai":
                raise LlmInvalidRequestError("Cannot replay reasoning from a different provider")

            payload = dict(item.payload)
            if payload.get("type") != "reasoning":
                raise LlmInvalidRequestError("Reasoning payload must have type=reasoning")
            converted.append(payload)
            continue

        raise LlmInvalidRequestError("Unsupported language model input item")

    return converted


def to_sdk_function_call(call: ToolCall) -> dict[str, Any]:
    converted: dict[str, Any] = {
        "type": "function_call",
        "call_id": call.id,
        "name": call.name,
        "arguments": json.dumps(call.arguments, ensure_ascii=False),
    }

    if call.provider_metadata is not None:
        provider_item_id = call.provider_metadata.get("item_id")
        if isinstance(provider_item_id, str) and provider_item_id:
            converted["id"] = provider_item_id

    return converted


def to_sdk_tool(tool: ToolDefinition) -> dict[str, Any]:
    parameters = to_strict_json_schema(tool.parameters) if tool.strict else tool.parameters
    return {
        "type": "function",
        "name": tool.name,
        "description": tool.description,
        "parameters": parameters,
        "strict": tool.strict,
    }


def _parse_response(
    response: Any,
    *,
    structured_output: LlmStructuredOutputSpec | None = None,
) -> LlmResponse:
    if _field(response, "error") is not None:
        raise LlmProviderError("Language model response failed")

    status = _field(response, "status")
    usage = to_llm_usage(_field(response, "usage"))

    if status == "incomplete":
        _raise_incomplete_response(response, usage=usage)

    if status != "completed":
        raise LlmProviderError("Language model response did not complete")

    output = _field(response, "output")
    if not isinstance(output, (list, tuple)) or not output:
        raise LlmProviderError("Language model returned no output items")

    tool_calls: list[ToolCall] = []
    final_text_parts: list[str] = []
    output_items: list[LlmContextItem] = []
    call_item_index: int | None = None

    for upstream_item in output:
        item_type = _field(upstream_item, "type")

        if item_type == "reasoning":
            output_items.append(
                LlmReasoningItem(
                    provider="openai",
                    payload=_dump_item(upstream_item),
                )
            )
            continue

        if item_type == "function_call":
            if call_item_index is None:
                call_item_index = len(output_items)
            tool_calls.append(_parse_tool_call(upstream_item))
            continue

        if item_type == "message":
            text = _parse_message_text(
                upstream_item,
                structured_output=structured_output is not None,
            )
            if not text:
                continue

            output_items.append(LlmMessage(role="assistant", content=text))
            if _field(upstream_item, "phase") != "commentary":
                final_text_parts.append(text)
            continue

        raise LlmProviderError(f"Unsupported Responses output item: {item_type!r}")

    if structured_output is not None:
        if tool_calls:
            raise LlmProviderError("Expected structured output but received tool calls")
        if not final_text_parts:
            raise LlmProviderError("Language model returned no structured output")

        raw_text = "".join(final_text_parts)
        try:
            data = json.loads(raw_text)
        except json.JSONDecodeError as exc:
            raise LlmProviderError(
                "Language model returned invalid JSON for structured output"
            ) from exc

        if not isinstance(data, dict):
            raise LlmProviderError("Structured output must be a JSON object")

        return LlmResponse(
            structured_output=LlmStructuredOutputResult(
                name=structured_output.name,
                data=data,
            ),
            output_items=tuple(output_items),
            usage=usage,
        )

    if tool_calls:
        if final_text_parts:
            raise LlmProviderError("Language model returned both final text and tool calls")

        call_item = LlmToolCallsMessage(tool_calls=tuple(tool_calls))
        if call_item_index is None:
            output_items.append(call_item)
        else:
            output_items.insert(call_item_index, call_item)

        return LlmResponse(
            tool_calls=tuple(tool_calls),
            output_items=tuple(output_items),
            usage=usage,
        )

    if not final_text_parts:
        raise LlmProviderError("Language model returned no final text or tool calls")

    return LlmResponse(
        message=LlmAssistantMessage(
            role="assistant",
            content="".join(final_text_parts),
        ),
        output_items=tuple(output_items),
        usage=usage,
    )


def _parse_message_text(
    item: Any,
    *,
    structured_output: bool,
) -> str:
    content = _field(item, "content")
    if not isinstance(content, (list, tuple)):
        raise LlmProviderError("Responses message contains invalid content")

    text_parts: list[str] = []

    for part in content:
        part_type = _field(part, "type")

        if part_type == "output_text":
            text = _field(part, "text")
            if isinstance(text, str):
                text_parts.append(text)
            continue

        if part_type == "refusal":
            if structured_output:
                raise LlmProviderError("Language model refused the structured output request")
            refusal = _field(part, "refusal")
            if isinstance(refusal, str):
                text_parts.append(refusal)
            continue

        raise LlmProviderError(f"Unsupported Responses message content: {part_type!r}")

    return "".join(text_parts)


def _parse_tool_call(item: Any) -> ToolCall:
    call_id = _field(item, "call_id")
    name = _field(item, "name")
    encoded_arguments = _field(item, "arguments")
    provider_item_id = _field(item, "id")

    if not isinstance(call_id, str) or not call_id:
        raise LlmProviderError("Responses function call has no call_id")
    if not isinstance(name, str) or not name:
        raise LlmProviderError("Responses function call has no name")
    if not isinstance(encoded_arguments, str):
        raise LlmProviderError("Responses function call has invalid arguments")

    try:
        arguments = json.loads(encoded_arguments)
    except json.JSONDecodeError as exc:
        raise LlmProviderError("Language model returned invalid function arguments") from exc

    if not isinstance(arguments, dict):
        raise LlmProviderError("Function arguments must be a JSON object")

    provider_metadata = (
        {"item_id": provider_item_id}
        if isinstance(provider_item_id, str) and provider_item_id
        else None
    )
    return ToolCall(
        id=call_id,
        name=name,
        arguments=arguments,
        provider_metadata=provider_metadata,
    )


def to_llm_usage(upstream_usage: Any) -> LlmUsage:
    if upstream_usage is None:
        raise LlmProviderError("Language model returned no usage")

    try:
        return LlmUsage(
            input_tokens=upstream_usage.input_tokens,
            output_tokens=upstream_usage.output_tokens,
        )
    except (AttributeError, TypeError, ValidationError) as exc:
        raise LlmProviderError("Language model returned invalid usage") from exc


def _raise_incomplete_response(
    response: Any,
    *,
    usage: LlmUsage | None = None,
) -> None:
    incomplete_details = _field(response, "incomplete_details")
    reason = _field(incomplete_details, "reason")

    if reason == "max_output_tokens":
        raise LlmOutputTruncatedError(
            "Language model output was truncated",
            usage=usage or to_llm_usage(_field(response, "usage")),
        )

    raise LlmProviderError("Language model response was incomplete")


def _dump_item(item: Any) -> dict[str, Any]:
    if hasattr(item, "model_dump"):
        payload = item.model_dump(mode="json", exclude_none=True)
    elif isinstance(item, dict):
        payload = dict(item)
    else:
        raise LlmProviderError("Responses item cannot be serialized")

    if not isinstance(payload, dict):
        raise LlmProviderError("Responses item did not serialize to an object")
    return payload


def _field(value: Any, name: str) -> Any:
    if isinstance(value, dict):
        return value.get(name)
    return getattr(value, name, None)

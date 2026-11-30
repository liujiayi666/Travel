import json
from collections.abc import AsyncGenerator
from typing import Any, cast

from openai import APIError, APITimeoutError, AsyncOpenAI
from openai.types import CompletionUsage
from openai.types.chat import ChatCompletionMessageParam, ChatCompletionToolParam
from pydantic import ValidationError

from app.agent.contracts import ToolCall, ToolDefinition
from app.llm.contracts import (
    LlmAssistantMessage,
    LlmContextMessage,
    LlmMessage,
    LlmRequest,
    LlmResponse,
    LlmTextDelta,
    LlmToolCallsMessage,
    LlmToolResultMessage,
    LlmUsage,
)
from app.llm.errors import LlmInvalidRequestError, LlmProviderError, LlmTimeoutError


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
        if not request.messages:
            raise LlmInvalidRequestError("Language model request has no messages")
        messages = [to_sdk_message(message) for message in request.messages]
        arguments: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "max_tokens": self.max_tokens,
        }
        if request.tools:
            arguments["tools"] = [to_sdk_tool(tool) for tool in request.tools]
            arguments["tool_choice"] = "auto"

        try:
            completion = await self._client.chat.completions.create(**arguments)
        except APITimeoutError as exc:
            raise LlmTimeoutError("Language model request timed out") from exc
        except APIError as exc:
            raise LlmProviderError("Language model request failed") from exc
        if not completion.choices:
            raise LlmProviderError("Language model returned no choices")
        content = completion.choices[0].message.content
        upstream_message = completion.choices[0].message
        upstream_tool_calls = getattr(upstream_message, "tool_calls", None) or []
        usage = to_llm_usage(
            completion.usage,
            reconcile_output_tokens_with_total=self._reconcile_output_tokens_with_total,
        )
        if upstream_tool_calls:
            tool_calls = tuple(
                to_application_tool_call(upstream_call) for upstream_call in upstream_tool_calls
            )
            return LlmResponse(
                tool_calls=tool_calls,
                usage=usage,
            )

        if content is None or not content.strip():
            raise LlmProviderError("Language model returned no text")
        return LlmResponse(
            message=LlmAssistantMessage(role="assistant", content=content), usage=usage
        )

    async def stream(self, request: LlmRequest) -> AsyncGenerator[LlmTextDelta, None]:
        if request.tools:
            raise LlmInvalidRequestError("Tool calls are not supported in streaming mode")
        if not request.messages:
            raise LlmInvalidRequestError("Language model request has no messages")

        messages = [to_sdk_message(message) for message in request.messages]

        upstream_stream = None
        produced_text = False

        try:
            upstream_stream = await self._client.chat.completions.create(
                model=self.model, messages=messages, max_tokens=self.max_tokens, stream=True
            )

            async for chunk in upstream_stream:
                if not chunk.choices:
                    continue
                content = chunk.choices[0].delta.content
                if not content:
                    continue

                produced_text = True
                yield LlmTextDelta(text=content)
            if not produced_text:
                raise LlmProviderError("Language model returned no text")

        except APITimeoutError as exc:
            raise LlmTimeoutError("Language model request timed out") from exc
        except APIError as exc:
            raise LlmProviderError("Language model request failed") from exc
        finally:
            if upstream_stream is not None:
                await upstream_stream.close()


def to_sdk_message(message: LlmContextMessage) -> ChatCompletionMessageParam:
    if isinstance(message, LlmToolCallsMessage):
        return cast(
            ChatCompletionMessageParam,
            {
                "role": "assistant",
                "content": None,
                "tool_calls": to_sdk_tool_calls(message.tool_calls),
            },
        )

    if isinstance(message, LlmToolResultMessage):
        result = message.tool_result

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

    assert isinstance(message, LlmMessage)
    if message.role not in ("system", "user", "assistant"):
        raise LlmInvalidRequestError(f"Unsupported message role: {message.role}")

    return cast(
        ChatCompletionMessageParam,
        {
            "role": message.role,
            "content": message.content,
        },
    )


def to_sdk_tool(tool: ToolDefinition) -> ChatCompletionToolParam:
    return cast(
        ChatCompletionToolParam,
        {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description,
                "parameters": tool.parameters,
            },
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

from collections.abc import Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager
from typing import Any, Literal

import httpx
import openai
from langchain_core.exceptions import (
    ModelAPIError,
    ModelConnectionError,
    ModelError,
    ModelRateLimitError,
    ModelRefusalError,
    ModelTimeoutError,
    OutputParserException,
)
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.messages.ai import UsageMetadata
from pydantic import BaseModel

from app.llm_langchain.errors import (
    LangChainOutputTruncatedError,
    LangChainProviderError,
    LangChainResponseError,
    LangChainStructuredOutputError,
    LangChainTimeoutError,
)


def require_completed_message(message: BaseMessage) -> AIMessage:
    if not isinstance(message, AIMessage):
        raise LangChainResponseError("model did not return an AIMessage")

    finish_state = _finish_state(message)
    if finish_state == "truncated":
        raise LangChainOutputTruncatedError(
            "model output was truncated",
            usage=_optional_usage(message),
        )
    if finish_state == "failed":
        raise LangChainResponseError("model response did not complete")

    return message


def require_usage(message: AIMessage) -> UsageMetadata:
    usage_metadata = message.usage_metadata
    if usage_metadata is None:
        raise LangChainResponseError("model response has no usage metadata")

    input_tokens = usage_metadata.get("input_tokens")
    output_tokens = usage_metadata.get("output_tokens")
    if not isinstance(input_tokens, int) or not isinstance(output_tokens, int):
        raise LangChainResponseError("model response has invalid usage metadata")
    if input_tokens < 0 or output_tokens < 0:
        raise LangChainResponseError("model response has invalid usage metadata")

    return usage_metadata


def require_structured_output[ModelT: BaseModel](
    payload: object,
    *,
    model_type: type[ModelT],
) -> tuple[ModelT, AIMessage]:
    if not isinstance(payload, Mapping):
        raise LangChainResponseError("structured output wrapper returned an invalid payload")

    raw = payload.get("raw")
    if not isinstance(raw, AIMessage):
        raise LangChainResponseError("structured output did not preserve the raw AIMessage")

    completed = require_completed_message(raw)
    usage = require_usage(completed)

    parsing_error = payload.get("parsing_error")
    if parsing_error is not None:
        raise LangChainStructuredOutputError(
            "model returned invalid structured output",
            usage=usage,
        ) from parsing_error

    parsed = payload.get("parsed")
    if parsed is None:
        tool_names = tuple(
            call["name"] for call in completed.tool_calls if isinstance(call.get("name"), str)
        )
        raise LangChainStructuredOutputError(
            (
                f"model did not return {model_type.__name__} structured output; "
                f"tool_calls={tool_names!r}"
            ),
            usage=usage,
        )

    if not isinstance(parsed, model_type):
        raise LangChainStructuredOutputError(
            (
                f"structured output parser returned {type(parsed).__name__}; "
                f"expected {model_type.__name__}"
            ),
            usage=usage,
        )

    return parsed, completed


def translate_provider_errors() -> AbstractContextManager[None]:
    return _translate_provider_errors()


@contextmanager
def _translate_provider_errors() -> Iterator[None]:
    try:
        yield
    except (
        ModelTimeoutError,
        openai.APITimeoutError,
        httpx.TimeoutException,
    ):
        raise LangChainTimeoutError("language model request timed out") from None
    except ModelRefusalError as exc:
        raise LangChainResponseError("language model refused the request") from exc
    except OutputParserException as exc:
        raise LangChainResponseError("language model output could not be parsed") from exc
    except (
        ModelConnectionError,
        ModelRateLimitError,
        ModelAPIError,
        openai.APIError,
    ) as exc:
        raise LangChainProviderError("language model request failed") from exc
    except ModelError as exc:
        raise LangChainProviderError("language model call failed") from exc


def _optional_usage(message: AIMessage) -> UsageMetadata | None:
    try:
        return require_usage(message)
    except LangChainResponseError:
        return None


def _finish_state(message: AIMessage) -> Literal["ok", "truncated", "failed"]:
    metadata = message.response_metadata
    status = metadata.get("status")

    if status == "failed":
        return "failed"

    if status == "incomplete":
        details = metadata.get("incomplete_details")
        reason = _field(details, "reason")
        if reason in {"max_output_tokens", "max_tokens"}:
            return "truncated"
        return "failed"

    finish_reason = str(metadata.get("finish_reason", "")).lower()
    if finish_reason in {"length", "max_tokens"}:
        return "truncated"
    if finish_reason in {"error", "content_filter"}:
        return "failed"

    return "ok"


def _field(value: Any, name: str) -> Any:
    if isinstance(value, Mapping):
        return value.get(name)
    return getattr(value, name, None)

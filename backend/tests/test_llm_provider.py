from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from openai import APIError, APITimeoutError, AsyncOpenAI

from app.llm.contracts import (
    LlmAssistantMessage,
    LlmMessage,
    LlmModelResponseCompleted,
    LlmRequest,
    LlmTextDelta,
    LlmTextRole,
    LlmUsage,
)
from app.llm.errors import (
    LlmInvalidRequestError,
    LlmOutputTruncatedError,
    LlmProviderError,
    LlmTimeoutError,
)
from app.llm.openai_compatible_provider import (
    OpenAICompatibleProvider,
    to_sdk_message,
)

MAX_TOKENS = 1000
TEST_USAGE = SimpleNamespace(prompt_tokens=12, completion_tokens=4)


def make_client(
    create_result: object = None,
    *,
    create_error: Exception | None = None,
) -> tuple[AsyncOpenAI, AsyncMock]:
    create = AsyncMock(return_value=create_result, side_effect=create_error)
    client = SimpleNamespace(
        chat=SimpleNamespace(completions=SimpleNamespace(create=create)),
    )
    return cast(AsyncOpenAI, client), create


def make_completion(
    content: str | None,
    *,
    finish_reason: str | None = None,
):
    message = SimpleNamespace(content=content)
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                message=message,
                finish_reason=finish_reason,
            )
        ],
        usage=TEST_USAGE,
    )


def make_streaming_chunk(
    content: str | None,
    *,
    tool_calls: list[object] | None = None,
    usage: object | None = None,
    finish_reason: str | None = None,
):
    delta = SimpleNamespace(
        content=content,
        tool_calls=tool_calls,
    )
    return SimpleNamespace(
        choices=[
            SimpleNamespace(
                delta=delta,
                finish_reason=finish_reason,
            )
        ],
        usage=usage,
    )


def make_usage_chunk(usage: object = TEST_USAGE):
    return SimpleNamespace(choices=[], usage=usage)


class FakeAsyncStream:
    def __init__(
        self,
        chunks: list[object],
        *,
        error: Exception | None = None,
        error_after: int | None = None,
    ) -> None:
        self.chunks = chunks
        self.error = error
        self.error_after = error_after
        self.index = 0
        self.closed = False

    def __aiter__(self) -> "FakeAsyncStream":
        return self

    async def __anext__(self):
        if self.index >= len(self.chunks):
            if self.error is not None and self.error_after == self.index:
                error = self.error
                self.error = None
                raise error
            raise StopAsyncIteration

        chunk = self.chunks[self.index]
        self.index += 1
        return chunk

    async def close(self) -> None:
        self.closed = True


def make_provider(
    client: AsyncOpenAI,
    *,
    reconcile_output_tokens_with_total: bool = False,
) -> OpenAICompatibleProvider:
    return OpenAICompatibleProvider(
        client,
        "test-model",
        MAX_TOKENS,
        reconcile_output_tokens_with_total=reconcile_output_tokens_with_total,
    )


def make_message(
    text: str = "hello",
    *,
    role: LlmTextRole = "user",
) -> LlmMessage:
    return LlmMessage(role=role, content=text)


@pytest.mark.anyio
async def test_provider_returns_assistant_message_and_maps_messages_to_sdk() -> None:
    client, create = make_client(make_completion("杭州周末可以去西湖。"))
    provider = make_provider(client)

    request = LlmRequest(messages=[make_message("杭州周末去哪玩？")])

    response = await provider.complete(request)

    assert response.message == LlmAssistantMessage(
        role="assistant",
        content="杭州周末可以去西湖。",
    )
    assert response.usage == LlmUsage(input_tokens=12, output_tokens=4)
    create.assert_awaited_once()
    await_args = create.await_args
    assert await_args is not None
    call = await_args.kwargs
    assert call["model"] == "test-model"
    assert call["max_tokens"] == MAX_TOKENS
    assert call["messages"] == [
        {
            "role": "user",
            "content": "杭州周末去哪玩？",
        }
    ]


@pytest.mark.anyio
async def test_provider_uses_request_task_output_budget() -> None:
    client, create = make_client(make_completion("回答"))
    provider = make_provider(client)

    await provider.complete(
        LlmRequest(
            messages=[make_message()],
            max_output_tokens=256,
        )
    )

    call = create.await_args.kwargs
    assert call["max_tokens"] == 256


@pytest.mark.anyio
async def test_provider_rejects_task_budget_above_provider_limit() -> None:
    client, create = make_client(make_completion("unused"))
    provider = make_provider(client)

    with pytest.raises(LlmInvalidRequestError, match="exceeds the provider limit"):
        await provider.complete(
            LlmRequest(
                messages=[make_message()],
                max_output_tokens=MAX_TOKENS + 1,
            )
        )

    create.assert_not_awaited()


@pytest.mark.anyio
async def test_provider_reports_truncated_completion_before_tool_parsing() -> None:
    client, _ = make_client(
        make_completion(
            None,
            finish_reason="length",
        )
    )
    provider = make_provider(client)

    with pytest.raises(LlmOutputTruncatedError, match="truncated") as exc_info:
        await provider.complete(LlmRequest(messages=[make_message()]))

    assert exc_info.value.usage == LlmUsage(input_tokens=12, output_tokens=4)


@pytest.mark.anyio
async def test_provider_reconciles_reported_total_tokens_into_output_usage() -> None:
    client, _ = make_client(
        SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="回答"))],
            usage=SimpleNamespace(prompt_tokens=12, completion_tokens=4, total_tokens=20),
        )
    )
    provider = make_provider(client, reconcile_output_tokens_with_total=True)

    response = await provider.complete(LlmRequest(messages=[make_message("杭州周末去哪玩？")]))

    assert response.usage == LlmUsage(input_tokens=12, output_tokens=8)


@pytest.mark.anyio
async def test_provider_rejects_empty_messages() -> None:
    client, create = make_client(make_completion("unused"))
    provider = make_provider(client)

    with pytest.raises(LlmInvalidRequestError, match="no messages"):
        await provider.complete(LlmRequest(messages=[]))

    create.assert_not_awaited()


@pytest.mark.anyio
async def test_provider_rejects_empty_choices() -> None:
    client, _ = make_client(SimpleNamespace(choices=[]))
    provider = make_provider(client)

    with pytest.raises(LlmProviderError, match="no choices"):
        await provider.complete(LlmRequest(messages=[make_message()]))


@pytest.mark.anyio
@pytest.mark.parametrize("content", [None, "", "   "])
async def test_provider_rejects_missing_or_blank_text(content: str | None) -> None:
    client, _ = make_client(make_completion(content))
    provider = make_provider(client)

    with pytest.raises(LlmProviderError, match="no text"):
        await provider.complete(LlmRequest(messages=[make_message()]))


@pytest.mark.parametrize("role", ["system", "assistant", "user"])
def test_provider_maps_supported_message_roles(role: LlmTextRole) -> None:
    message = make_message(role=role)

    assert to_sdk_message(message) == {
        "role": role,
        "content": "hello",
    }


def test_provider_rejects_invalid_message_roles() -> None:
    message = LlmMessage.model_construct(role="tool", content="hello")

    with pytest.raises(LlmInvalidRequestError, match="Unsupported message role"):
        to_sdk_message(message)


@pytest.mark.anyio
async def test_provider_maps_sdk_timeout() -> None:
    sdk_error = APITimeoutError(request=cast(Any, None))
    client, _ = make_client(create_error=sdk_error)
    provider = make_provider(client)

    with pytest.raises(LlmTimeoutError) as exc_info:
        await provider.complete(LlmRequest(messages=[make_message()]))

    assert exc_info.value.__cause__ is sdk_error


@pytest.mark.anyio
async def test_provider_maps_sdk_api_error() -> None:
    sdk_error = APIError("upstream failed", request=cast(Any, None), body=None)
    client, _ = make_client(create_error=sdk_error)
    provider = make_provider(client)

    with pytest.raises(LlmProviderError) as exc_info:
        await provider.complete(LlmRequest(messages=[make_message()]))

    assert exc_info.value.__cause__ is sdk_error


@pytest.mark.anyio
async def test_provider_streams_non_empty_text_and_closes_upstream() -> None:
    upstream = FakeAsyncStream(
        [
            make_streaming_chunk("先去"),
            make_streaming_chunk(None),
            make_streaming_chunk("西湖"),
            make_streaming_chunk(""),
            make_streaming_chunk("。"),
            make_usage_chunk(),
        ]
    )
    client, create = make_client(upstream)
    provider = make_provider(client)
    request = LlmRequest(messages=[make_message("杭州玩两天")])

    events = [event async for event in provider.stream(request)]

    assert [event.text for event in events if isinstance(event, LlmTextDelta)] == [
        "先去",
        "西湖",
        "。",
    ]
    assert isinstance(events[-1], LlmModelResponseCompleted)
    assert events[-1].response.message == LlmAssistantMessage(content="先去西湖。")
    assert events[-1].response.usage == LlmUsage(
        input_tokens=12,
        output_tokens=4,
    )
    assert upstream.closed is True
    create.assert_awaited_once()
    await_args = create.await_args
    assert await_args is not None
    call = await_args.kwargs
    assert call["model"] == "test-model"
    assert call["max_tokens"] == MAX_TOKENS
    assert call["stream"] is True
    assert call["stream_options"] == {"include_usage": True}
    assert call["messages"] == [{"role": "user", "content": "杭州玩两天"}]


@pytest.mark.anyio
async def test_provider_reports_truncated_stream() -> None:
    upstream = FakeAsyncStream(
        [
            make_streaming_chunk(
                "未完成",
                finish_reason="length",
            ),
            make_usage_chunk(),
        ]
    )
    client, _ = make_client(upstream)
    provider = make_provider(client)
    received: list[str] = []

    with pytest.raises(LlmOutputTruncatedError, match="truncated") as exc_info:
        async for event in provider.stream(
            LlmRequest(messages=[make_message()]),
        ):
            if isinstance(event, LlmTextDelta):
                received.append(event.text)

    assert received == ["未完成"]
    assert exc_info.value.usage == LlmUsage(input_tokens=12, output_tokens=4)
    assert upstream.closed is True


@pytest.mark.anyio
async def test_provider_maps_midstream_api_error_and_closes_upstream() -> None:
    sdk_error = APIError("upstream failed", request=cast(Any, None), body=None)
    upstream = FakeAsyncStream(
        [make_streaming_chunk("先去")],
        error=sdk_error,
        error_after=1,
    )
    client, _ = make_client(upstream)
    provider = make_provider(client)
    received: list[str] = []

    with pytest.raises(LlmProviderError) as exc_info:
        async for event in provider.stream(
            LlmRequest(messages=[make_message("杭州玩两天")]),
        ):
            if isinstance(event, LlmTextDelta):
                received.append(event.text)

    assert received == ["先去"]
    assert exc_info.value.__cause__ is sdk_error
    assert upstream.closed is True


@pytest.mark.anyio
async def test_provider_rejects_stream_without_usable_text() -> None:
    upstream = FakeAsyncStream(
        [
            make_streaming_chunk(None),
            make_streaming_chunk(""),
            make_usage_chunk(),
        ]
    )
    client, _ = make_client(upstream)
    provider = make_provider(client)

    with pytest.raises(LlmProviderError, match="no text"):
        async for _ in provider.stream(
            LlmRequest(messages=[make_message("杭州玩两天")]),
        ):
            pass

    assert upstream.closed is True


@pytest.mark.anyio
async def test_provider_closes_upstream_when_consumer_stops() -> None:
    upstream = FakeAsyncStream(
        [
            make_streaming_chunk("先去"),
            make_streaming_chunk("西湖"),
            make_usage_chunk(),
        ]
    )
    client, _ = make_client(upstream)
    provider = make_provider(client)
    stream = provider.stream(LlmRequest(messages=[make_message("杭州玩两天")]))

    first_event = await anext(stream)
    await stream.aclose()

    assert isinstance(first_event, LlmTextDelta)
    assert first_event.text == "先去"
    assert upstream.closed is True

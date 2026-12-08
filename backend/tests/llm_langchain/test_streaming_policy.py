import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Callable
from typing import Any, cast

import pytest
from langchain_core.exceptions import ModelTimeoutError
from langchain_core.messages import AIMessageChunk

from app.llm_langchain import policies
from app.llm_langchain.errors import LangChainResponseError

_astream_with_safe_retry = getattr(
    policies,
    "astream_with_safe_retry",
    None,
)

pytestmark = pytest.mark.skipif(
    _astream_with_safe_retry is None,
    reason="astream_with_safe_retry is not implemented yet",
)

astream_with_safe_retry = cast(
    Callable[..., AsyncIterator[AIMessageChunk]],
    _astream_with_safe_retry,
)


type StreamItem = AIMessageChunk | BaseException


class ScriptedStreamRunnable:
    def __init__(self, attempts: list[list[StreamItem]]) -> None:
        self._attempts = attempts
        self.calls = 0
        self.closed = 0

    def astream(
        self,
        input_: Any,
        **kwargs: Any,
    ) -> AsyncGenerator[AIMessageChunk, None]:
        del input_, kwargs
        attempt = self._attempts[self.calls]
        self.calls += 1

        async def stream() -> AsyncGenerator[AIMessageChunk, None]:
            try:
                for item in attempt:
                    if isinstance(item, BaseException):
                        raise item
                    yield item
            finally:
                self.closed += 1

        return stream()


class ClosableAsyncIterator:
    def __init__(self, items: list[StreamItem]) -> None:
        self._items = iter(items)
        self.closed = False

    def __aiter__(self) -> "ClosableAsyncIterator":
        return self

    async def __anext__(self) -> AIMessageChunk:
        try:
            item = next(self._items)
        except StopIteration:
            raise StopAsyncIteration from None

        if isinstance(item, BaseException):
            raise item
        return item

    async def aclose(self) -> None:
        self.closed = True


class ClosableIteratorRunnable:
    def __init__(self, items: list[StreamItem]) -> None:
        self._items = items
        self.iterator: ClosableAsyncIterator | None = None

    def astream(
        self,
        input_: Any,
        **kwargs: Any,
    ) -> ClosableAsyncIterator:
        del input_, kwargs
        self.iterator = ClosableAsyncIterator(self._items)
        return self.iterator


async def _consume(
    runnable: ScriptedStreamRunnable,
    *,
    max_retries: int,
) -> list[AIMessageChunk]:
    chunks: list[AIMessageChunk] = []

    async for chunk in astream_with_safe_retry(
        runnable,
        "request",
        max_retries=max_retries,
    ):
        chunks.append(chunk)

    return chunks


@pytest.mark.anyio
async def test_stream_retries_when_attempt_returns_no_chunks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    runnable = ScriptedStreamRunnable(
        [
            [ModelTimeoutError("timed out")],
            [AIMessageChunk(content="ok")],
        ]
    )

    chunks = await _consume(runnable, max_retries=1)

    assert [chunk.text for chunk in chunks] == ["ok"]
    assert runnable.calls == 2
    assert runnable.closed == 2


@pytest.mark.anyio
async def test_stream_retries_empty_successful_attempt(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    runnable = ScriptedStreamRunnable(
        [
            [],
            [AIMessageChunk(content="ok")],
        ]
    )

    chunks = await _consume(runnable, max_retries=1)

    assert [chunk.text for chunk in chunks] == ["ok"]
    assert runnable.calls == 2
    assert runnable.closed == 2


@pytest.mark.anyio
async def test_stream_does_not_retry_after_any_chunk_is_returned(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    runnable = ScriptedStreamRunnable(
        [
            [AIMessageChunk(content=""), ModelTimeoutError("timed out")],
            [AIMessageChunk(content="duplicate")],
        ]
    )

    chunks: list[AIMessageChunk] = []
    with pytest.raises(ModelTimeoutError):
        async for chunk in astream_with_safe_retry(
            runnable,
            "request",
            max_retries=3,
        ):
            chunks.append(chunk)

    assert [chunk.text for chunk in chunks] == [""]
    assert runnable.calls == 1
    assert runnable.closed == 1


@pytest.mark.anyio
async def test_stream_does_not_retry_after_first_text_delta(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    runnable = ScriptedStreamRunnable(
        [
            [AIMessageChunk(content="partial"), ModelTimeoutError("timed out")],
        ]
    )

    chunks: list[AIMessageChunk] = []
    with pytest.raises(ModelTimeoutError):
        async for chunk in astream_with_safe_retry(
            runnable,
            "request",
            max_retries=3,
        ):
            chunks.append(chunk)

    assert [chunk.text for chunk in chunks] == ["partial"]
    assert runnable.calls == 1
    assert runnable.closed == 1


@pytest.mark.anyio
async def test_stream_does_not_retry_after_first_tool_call_fragment(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    runnable = ScriptedStreamRunnable(
        [
            [
                AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        {
                            "name": "get_weather",
                            "args": '{"city":',
                            "id": "call_weather_1",
                            "index": 0,
                        }
                    ],
                ),
                ModelTimeoutError("timed out"),
            ],
        ]
    )

    chunks: list[AIMessageChunk] = []
    with pytest.raises(ModelTimeoutError):
        async for chunk in astream_with_safe_retry(
            runnable,
            "request",
            max_retries=3,
        ):
            chunks.append(chunk)

    assert len(chunks) == 1
    assert runnable.calls == 1


@pytest.mark.anyio
async def test_stream_with_zero_retries_raises_after_empty_successful_attempt() -> None:
    runnable = ScriptedStreamRunnable([[]])
    chunks: list[AIMessageChunk] = []

    with pytest.raises(LangChainResponseError, match="no chunks"):
        async for chunk in astream_with_safe_retry(
            runnable,
            "request",
            max_retries=0,
        ):
            chunks.append(chunk)

    assert chunks == []
    assert runnable.calls == 1
    assert runnable.closed == 1


@pytest.mark.anyio
async def test_stream_cancellation_is_not_retried(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def no_sleep(_: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)
    runnable = ScriptedStreamRunnable(
        [
            [AIMessageChunk(content="partial"), asyncio.CancelledError()],
        ]
    )

    chunks: list[AIMessageChunk] = []
    with pytest.raises(asyncio.CancelledError):
        async for chunk in astream_with_safe_retry(
            runnable,
            "request",
            max_retries=3,
        ):
            chunks.append(chunk)

    assert [chunk.text for chunk in chunks] == ["partial"]
    assert runnable.calls == 1
    assert runnable.closed == 1


@pytest.mark.anyio
async def test_stream_closes_custom_async_iterator_on_cancellation() -> None:
    runnable = ClosableIteratorRunnable(
        [AIMessageChunk(content="partial"), asyncio.CancelledError()]
    )
    chunks: list[AIMessageChunk] = []

    with pytest.raises(asyncio.CancelledError):
        async for chunk in astream_with_safe_retry(
            runnable,
            "request",
            max_retries=3,
        ):
            chunks.append(chunk)

    assert [chunk.text for chunk in chunks] == ["partial"]
    assert runnable.iterator is not None
    assert runnable.iterator.closed is True

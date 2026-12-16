import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import suppress
from typing import cast

from anyio import CancelScope
from starlette.responses import StreamingResponse
from starlette.types import Send


class _StreamDone:
    __slots__ = ()


_STREAM_DONE = _StreamDone()


class ClosingStreamingResponse(StreamingResponse):
    """Close the response body iterator when the HTTP stream terminates."""

    async def stream_response(self, send: Send) -> None:
        try:
            await super().stream_response(send)
        finally:
            close = getattr(self.body_iterator, "aclose", None)
            if callable(close):
                with CancelScope(shield=True):
                    await cast(Callable[[], Awaitable[object]], close)()


async def cancel_on_close[T](
    source: AsyncIterator[T],
) -> AsyncGenerator[T, None]:
    queue: asyncio.Queue[T | BaseException | _StreamDone] = asyncio.Queue()

    async def execute() -> None:
        try:
            async for item in source:
                await queue.put(item)
        except BaseException as exc:  # noqa: BLE001 - preserve cancellation and terminal errors
            await queue.put(exc)
        finally:
            await queue.put(_STREAM_DONE)

    task = asyncio.create_task(execute())

    try:
        while True:
            item = await queue.get()

            if isinstance(item, _StreamDone):
                break
            if isinstance(item, BaseException):
                raise item
            yield item

        await task
    finally:
        if not task.done():
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

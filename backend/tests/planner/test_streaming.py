import asyncio
from contextlib import aclosing

import pytest
from starlette.requests import ClientDisconnect

from app.agents.planner.streaming import ClosingStreamingResponse


@pytest.mark.anyio
async def test_closing_streaming_response_closes_body_on_disconnect() -> None:
    cleaned_up = asyncio.Event()

    async def source():
        try:
            while True:
                yield b"chunk"
                await asyncio.sleep(0.01)
        finally:
            cleaned_up.set()

    async def body():
        async with aclosing(source()) as items:
            async for item in items:
                yield item

    async def receive():
        return {"type": "http.disconnect"}

    sent_body_chunks = 0

    async def send(message):
        nonlocal sent_body_chunks
        if message["type"] == "http.response.body":
            sent_body_chunks += 1
            if sent_body_chunks == 2:
                raise OSError("client disconnected")

    response = ClosingStreamingResponse(
        body(),
        media_type="text/plain",
    )
    scope = {
        "type": "http",
        "asgi": {"spec_version": "2.4"},
        "http_version": "1.1",
        "method": "GET",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [],
    }

    with pytest.raises(ClientDisconnect):
        await response(scope, receive, send)

    assert cleaned_up.is_set()


@pytest.mark.anyio
async def test_closing_streaming_response_closes_body_on_asgi_2_3_disconnect() -> None:
    cleaned_up = asyncio.Event()
    disconnected = asyncio.Event()

    async def source():
        try:
            while True:
                yield b"chunk"
                await asyncio.sleep(0.01)
        finally:
            cleaned_up.set()

    async def body():
        async with aclosing(source()) as items:
            async for item in items:
                yield item

    async def receive():
        await disconnected.wait()
        return {"type": "http.disconnect"}

    async def send(message):
        if message["type"] == "http.response.body":
            disconnected.set()

    response = ClosingStreamingResponse(
        body(),
        media_type="text/plain",
    )
    scope = {
        "type": "http",
        "asgi": {"spec_version": "2.3"},
        "http_version": "1.1",
        "method": "GET",
        "path": "/",
        "raw_path": b"/",
        "query_string": b"",
        "headers": [],
    }

    await response(scope, receive, send)

    assert cleaned_up.is_set()

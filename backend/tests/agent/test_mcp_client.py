import asyncio
from types import SimpleNamespace
from typing import Any, cast

import pytest
from mcp import Client

from app.agent.tools.errors import (
    McpCallError,
    McpConnectionError,
    ToolExecutionError,
    ToolTimeoutError,
)
from app.agent.tools.mcp.client import SdkMcpClient


def make_tool(
    name: str,
    *,
    description: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        name=name,
        description=description,
        input_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    )


class PagedSdkClient:
    def __init__(self, pages: list[SimpleNamespace]) -> None:
        self.pages = pages
        self.cursors: list[str | None] = []

    async def list_tools(self, *, cursor: str | None = None) -> SimpleNamespace:
        self.cursors.append(cursor)
        index = 0 if cursor is None else int(cursor)
        return self.pages[index]

    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> SimpleNamespace:
        return SimpleNamespace(
            content=[],
            structured_content={},
            is_error=False,
        )


@pytest.mark.anyio
async def test_list_tools_follows_cursor_and_returns_complete_catalog() -> None:
    sdk_client = PagedSdkClient(
        [
            SimpleNamespace(tools=[make_tool("first")], next_cursor="1"),
            SimpleNamespace(tools=[make_tool("second")], next_cursor=None),
        ]
    )
    client = SdkMcpClient(cast(Client, sdk_client), timeout=1.0)

    descriptors = await client.list_tools()

    assert [descriptor.remote_name for descriptor in descriptors] == ["first", "second"]
    assert sdk_client.cursors == [None, "1"]


@pytest.mark.anyio
async def test_list_tools_fails_closed_when_page_limit_is_reached() -> None:
    sdk_client = PagedSdkClient(
        [
            SimpleNamespace(tools=[make_tool("first")], next_cursor="1"),
            SimpleNamespace(tools=[make_tool("second")], next_cursor=None),
        ]
    )
    client = SdkMcpClient(
        cast(Client, sdk_client),
        timeout=1.0,
        max_tool_pages=1,
    )

    with pytest.raises(McpConnectionError) as exc_info:
        await client.list_tools()

    assert exc_info.value.code == "mcp_connection_failed"
    assert sdk_client.cursors == [None]


@pytest.mark.anyio
async def test_list_tools_fails_closed_when_catalog_limit_is_exceeded() -> None:
    sdk_client = PagedSdkClient(
        [
            SimpleNamespace(
                tools=[make_tool("first"), make_tool("second")],
                next_cursor=None,
            )
        ]
    )
    client = SdkMcpClient(
        cast(Client, sdk_client),
        timeout=1.0,
        max_tools=1,
    )

    with pytest.raises(ToolExecutionError) as exc_info:
        await client.list_tools()

    assert exc_info.value.code == "mcp_tool_catalog_limit"


class BlockingSdkClient:
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> SimpleNamespace:
        await asyncio.Event().wait()
        raise AssertionError("cancelled tool call must not return")


@pytest.mark.anyio
async def test_call_tool_maps_timeout_to_tool_timeout() -> None:
    client = SdkMcpClient(cast(Client, BlockingSdkClient()), timeout=0.01)

    with pytest.raises(ToolTimeoutError) as exc_info:
        await client.call_tool("search_places", {})

    assert exc_info.value.code == "tool_timeout"


class FailingSdkClient:
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> SimpleNamespace:
        raise RuntimeError("private SDK failure")


@pytest.mark.anyio
async def test_call_tool_hides_unknown_sdk_failure_behind_call_error() -> None:
    client = SdkMcpClient(cast(Client, FailingSdkClient()), timeout=1.0)

    with pytest.raises(McpCallError) as exc_info:
        await client.call_tool("search_places", {})

    assert exc_info.value.code == "mcp_call_failed"
    assert "private SDK failure" not in str(exc_info.value)


class DisconnectedSdkClient:
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> SimpleNamespace:
        raise OSError("pipe closed")


@pytest.mark.anyio
async def test_call_tool_maps_known_transport_failure_to_connection_error() -> None:
    client = SdkMcpClient(cast(Client, DisconnectedSdkClient()), timeout=1.0)

    with pytest.raises(McpConnectionError) as exc_info:
        await client.call_tool("search_places", {})

    assert exc_info.value.code == "mcp_connection_failed"


class ResultSdkClient:
    async def call_tool(
        self,
        name: str,
        arguments: dict[str, Any],
    ) -> SimpleNamespace:
        return SimpleNamespace(
            content=[{"type": "text", "text": "fallback"}],
            structured_content={"places": []},
            is_error=False,
        )


@pytest.mark.anyio
async def test_call_tool_preserves_normalized_result() -> None:
    client = SdkMcpClient(cast(Client, ResultSdkClient()), timeout=1.0)

    result = await client.call_tool("search_places", {"destination": "杭州"})

    assert result.content == [{"type": "text", "text": "fallback"}]
    assert result.structured_content == {"places": []}
    assert result.is_error is False

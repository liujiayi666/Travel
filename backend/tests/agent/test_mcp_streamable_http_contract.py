import os
import socket
import subprocess
import sys
import time
import uuid
from datetime import UTC, datetime
from functools import partial
from pathlib import Path
from types import TracebackType

import anyio
import httpx2
import pytest

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall
from app.agent.tools.errors import McpConnectionError, ToolTimeoutError
from app.agent.tools.mcp.manager import (
    McpToolManager,
    StreamableHttpMcpServerConfig,
)


def reserve_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_for_server(process: subprocess.Popen[bytes], port: int) -> None:
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        if process.poll() is not None:
            stderr = process.stderr.read().decode() if process.stderr is not None else ""
            raise AssertionError(f"MCP HTTP server exited early:\n{stderr}")
        try:
            with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                return
        except OSError:
            time.sleep(0.05)
    raise AssertionError("MCP HTTP server did not start")


def stop_server(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return

    process.terminate()
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


class FailingHttpClient:
    def __init__(self, *, error: Exception, **_kwargs: object) -> None:
        self._error = error

    async def __aenter__(self) -> None:
        raise self._error

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        return None


def make_context() -> AgentRuntimeContext:
    return AgentRuntimeContext(
        user_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
        conversation_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
        current_time=datetime(2026, 11, 30, 6, 0, tzinfo=UTC),
        timezone="Asia/Shanghai",
    )


@pytest.mark.anyio
async def test_manager_discovers_and_calls_streamable_http_server() -> None:
    port = reserve_free_port()
    server_path = (
        Path(__file__).resolve().parents[2] / "mcp_servers" / "travel_places" / "http_server.py"
    )
    environment = os.environ.copy()
    environment["MCP_HTTP_PORT"] = str(port)
    process = await anyio.to_thread.run_sync(
        partial(
            subprocess.Popen,
            [sys.executable, str(server_path)],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            env=environment,
        )
    )

    try:
        await anyio.to_thread.run_sync(wait_for_server, process, port)
        manager = McpToolManager(
            [
                StreamableHttpMcpServerConfig(
                    server_id="remote_places",
                    url=f"http://127.0.0.1:{port}/mcp",
                    allowed_tools=frozenset({"search_places"}),
                    parallel_safe_tools=frozenset({"search_places"}),
                    timeout=3,
                )
            ]
        )

        tools = await manager.start()

        assert [tool.definition.name for tool in tools] == ["mcp_remote_places_search_places"]

        try:
            result = await tools[0].execute(
                ToolCall(
                    id="call_http_places",
                    name="mcp_remote_places_search_places",
                    arguments={
                        "destination": "杭州",
                        "interests": ["museum"],
                    },
                ),
                make_context(),
            )
        finally:
            await manager.aclose()

        assert result.status == "success"
        assert result.source == "mcp:remote_places"
        assert result.data is not None
        assert [place["name"] for place in result.data["places"]] == [
            "浙江省博物馆",
            "中国丝绸博物馆",
        ]
    finally:
        await anyio.to_thread.run_sync(stop_server, process)


@pytest.mark.parametrize(
    ("transport_error", "expected_error"),
    [
        (httpx2.ConnectError("private transport detail"), McpConnectionError),
        (httpx2.ReadTimeout("private transport detail"), ToolTimeoutError),
    ],
)
@pytest.mark.anyio
async def test_http_start_maps_transport_failure_to_stable_tool_error(
    monkeypatch: pytest.MonkeyPatch,
    transport_error: Exception,
    expected_error: type[McpConnectionError] | type[ToolTimeoutError],
) -> None:
    monkeypatch.setattr(
        httpx2,
        "AsyncClient",
        partial(FailingHttpClient, error=transport_error),
    )
    manager = McpToolManager(
        [
            StreamableHttpMcpServerConfig(
                server_id="unavailable",
                url="http://127.0.0.1:1/mcp",
                allowed_tools=frozenset({"search_places"}),
                timeout=0.2,
            )
        ]
    )

    with pytest.raises(expected_error) as exc_info:
        await manager.start()

    assert exc_info.value.code == expected_error.code
    assert "private transport detail" not in str(exc_info.value)
    await manager.aclose()


@pytest.mark.parametrize(
    "url",
    [
        "http://example.com/mcp",
        "ftp://127.0.0.1/mcp",
        "https://user:password@example.com/mcp",
        "https:///missing-host",
    ],
)
def test_streamable_http_config_rejects_unsafe_url(url: str) -> None:
    with pytest.raises(ValueError):
        StreamableHttpMcpServerConfig(
            server_id="unsafe",
            url=url,
            allowed_tools=frozenset(),
            timeout=1,
        )


def test_streamable_http_config_rejects_invalid_event_size() -> None:
    with pytest.raises(ValueError, match="max_sse_event_bytes"):
        StreamableHttpMcpServerConfig(
            server_id="invalid",
            url="http://127.0.0.1:8765/mcp",
            max_sse_event_bytes=0,
            allowed_tools=frozenset(),
            timeout=1,
        )

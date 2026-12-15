from types import SimpleNamespace
from typing import cast

import pytest

from app.core.config import Settings
from app.tools import dependencies


class FakeHttpClient:
    def __init__(self, *, timeout: float) -> None:
        assert timeout > 0
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


def make_settings() -> Settings:
    return cast(
        Settings,
        SimpleNamespace(
            tool_request_timeout=3.0,
            tool_max_attempts=3,
            tool_retry_base_delay=0.2,
            tool_timeout=25.0,
        ),
    )


@pytest.mark.anyio
async def test_travel_tool_runtime_combines_providers_and_mcp_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http_client = FakeHttpClient(timeout=3.0)
    mcp_tools = (SimpleNamespace(name="amap_maps_text_search"),)

    def create_http_client(*, timeout: float) -> FakeHttpClient:
        assert timeout == 3.0
        return http_client

    async def load_mcp_tools(config: Settings):
        assert config is not None
        return mcp_tools

    monkeypatch.setattr(
        dependencies.httpx,
        "AsyncClient",
        create_http_client,
    )
    monkeypatch.setattr(
        dependencies,
        "load_concierge_mcp_tools",
        load_mcp_tools,
    )

    runtime = await dependencies.create_travel_tool_runtime(make_settings())

    assert runtime.http_client is http_client
    assert runtime.places_provider is not None
    assert runtime.weather_provider is not None
    assert runtime.mcp_tools == mcp_tools


@pytest.mark.anyio
async def test_travel_tool_runtime_closes_http_client_when_mcp_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http_client = FakeHttpClient(timeout=3.0)

    def create_http_client(*, timeout: float) -> FakeHttpClient:
        assert timeout == 3.0
        return http_client

    async def fail_mcp_loading(config: Settings):
        del config
        raise RuntimeError("MCP startup failed")

    monkeypatch.setattr(
        dependencies.httpx,
        "AsyncClient",
        create_http_client,
    )
    monkeypatch.setattr(
        dependencies,
        "load_concierge_mcp_tools",
        fail_mcp_loading,
    )

    with pytest.raises(RuntimeError, match="MCP startup failed"):
        await dependencies.create_travel_tool_runtime(make_settings())

    assert http_client.closed is True

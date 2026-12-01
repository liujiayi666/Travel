import sys
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any

import pytest

from app.agent.tools.errors import (
    McpInvalidToolDefinitionError,
    McpToolCatalogLimitError,
)
from app.agent.tools.mcp.client import McpCallResult, McpToolDescriptor
from app.agent.tools.mcp.manager import (
    AnyMcpServerConfig,
    McpClientFactory,
    McpServerConfig,
    McpToolManager,
    build_server_tools,
    make_public_tool_name,
)


def make_descriptor(name: str) -> McpToolDescriptor:
    return McpToolDescriptor(
        remote_name=name,
        description=f"Remote tool {name}",
        input_schema={
            "type": "object",
            "properties": {},
            "additionalProperties": False,
        },
    )


class FakeMcpClient:
    def __init__(self, descriptors: tuple[McpToolDescriptor, ...]) -> None:
        self.descriptors = descriptors
        self.closed = False

    async def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        return self.descriptors

    async def call_tool(
        self,
        remote_name: str,
        arguments: dict[str, Any],
    ) -> McpCallResult:
        return McpCallResult(
            content=[],
            structured_content={},
            is_error=False,
        )


def make_config(
    server_id: str,
    allowed_tools: set[str],
    parallel_safe_tools: set[str] | None = None,
    text_json_tools: set[str] | None = None,
) -> McpServerConfig:
    return McpServerConfig(
        server_id=server_id,
        command="unused",
        args=(),
        allowed_tools=frozenset(allowed_tools),
        timeout=1.0,
        parallel_safe_tools=frozenset(parallel_safe_tools or set()),
        text_json_tools=frozenset(text_json_tools or set()),
    )


@asynccontextmanager
async def make_factory(
    clients: dict[str, FakeMcpClient],
) -> AsyncGenerator[McpClientFactory]:
    @asynccontextmanager
    async def factory(config: AnyMcpServerConfig):
        if config.server_id == "broken":
            raise RuntimeError("connection failed")

        client = clients[config.server_id]
        try:
            yield client
        finally:
            client.closed = True

    yield factory


def test_make_public_tool_name_normalizes_remote_name() -> None:
    assert (
        make_public_tool_name("travel-places", "search.places/v2")
        == "mcp_travel_places_search_places_v2"
    )


def test_build_server_tools_filters_allowlist_and_maps_names() -> None:
    client = FakeMcpClient(())
    config = make_config(
        "travel_places",
        {"search_places"},
        {"search_places"},
    )

    tools = build_server_tools(
        config=config,
        descriptors=(
            make_descriptor("search_places"),
            make_descriptor("read_secret"),
        ),
        client=client,
    )

    assert [tool.definition.name for tool in tools] == ["mcp_travel_places_search_places"]
    assert tools[0].parallel_safe is True


def test_build_server_tools_rejects_missing_allowlisted_tool() -> None:
    with pytest.raises(McpInvalidToolDefinitionError):
        build_server_tools(
            config=make_config("travel_places", {"search_places"}),
            descriptors=(make_descriptor("other_tool"),),
            client=FakeMcpClient(()),
        )


def test_build_server_tools_rejects_duplicate_remote_names() -> None:
    with pytest.raises(McpInvalidToolDefinitionError):
        build_server_tools(
            config=make_config("travel_places", {"search_places"}),
            descriptors=(
                make_descriptor("search_places"),
                make_descriptor("search_places"),
            ),
            client=FakeMcpClient(()),
        )


def test_build_server_tools_rejects_parallel_safe_tool_outside_allowlist() -> None:
    with pytest.raises(McpInvalidToolDefinitionError):
        build_server_tools(
            config=make_config(
                "travel_places",
                {"search_places"},
                {"write_places"},
            ),
            descriptors=(make_descriptor("search_places"),),
            client=FakeMcpClient(()),
        )


def test_build_server_tools_rejects_text_json_tool_outside_allowlist() -> None:
    with pytest.raises(McpInvalidToolDefinitionError):
        build_server_tools(
            config=make_config(
                "travel_places",
                {"search_places"},
                text_json_tools={"read_secret"},
            ),
            descriptors=(make_descriptor("search_places"),),
            client=FakeMcpClient(()),
        )


@pytest.mark.anyio
async def test_manager_starts_once_and_closes_idempotently() -> None:
    first_client = FakeMcpClient((make_descriptor("search_places"),))
    config = make_config("travel_places", {"search_places"})

    async with make_factory({"travel_places": first_client}) as factory:
        manager = McpToolManager([config], client_factory=factory)
        started = await manager.start()
        started_again = await manager.start()

        assert [tool.definition.name for tool in started] == ["mcp_travel_places_search_places"]
        assert started_again is started
        assert first_client.closed is False

        await manager.aclose()
        await manager.aclose()

    assert first_client.closed is True


@pytest.mark.anyio
async def test_manager_closes_previous_connections_when_later_server_fails() -> None:
    first_client = FakeMcpClient((make_descriptor("search_places"),))
    clients = {
        "travel_places": first_client,
        "broken": FakeMcpClient(()),
    }
    configs = [
        make_config("travel_places", {"search_places"}),
        make_config("broken", set()),
    ]

    async with make_factory(clients) as factory:
        manager = McpToolManager(configs, client_factory=factory)

        with pytest.raises(RuntimeError):
            await manager.start()

    assert first_client.closed is True


@pytest.mark.anyio
async def test_manager_rejects_colliding_public_names() -> None:
    first_client = FakeMcpClient((make_descriptor("search_places"),))
    second_client = FakeMcpClient((make_descriptor("search_places"),))
    clients = {
        "travel-places": first_client,
        "travel_places": second_client,
    }
    configs = [
        make_config("travel-places", {"search_places"}),
        make_config("travel_places", {"search_places"}),
    ]

    async with make_factory(clients) as factory:
        manager = McpToolManager(configs, client_factory=factory)

        with pytest.raises(McpInvalidToolDefinitionError):
            await manager.start()

    assert first_client.closed is True
    assert second_client.closed is True


@pytest.mark.anyio
async def test_manager_merges_tools_from_multiple_servers_in_config_order() -> None:
    places_client = FakeMcpClient((make_descriptor("search_places"),))
    weather_client = FakeMcpClient((make_descriptor("get_forecast"),))
    clients = {
        "remote_places": places_client,
        "remote_weather": weather_client,
    }
    configs = [
        make_config("remote_places", {"search_places"}),
        make_config("remote_weather", {"get_forecast"}),
    ]

    async with make_factory(clients) as factory:
        manager = McpToolManager(configs, client_factory=factory)

        tools = await manager.start()

        assert [tool.definition.name for tool in tools] == [
            "mcp_remote_places_search_places",
            "mcp_remote_weather_get_forecast",
        ]
        assert places_client.closed is False
        assert weather_client.closed is False

        await manager.aclose()

    assert places_client.closed is True
    assert weather_client.closed is True


@pytest.mark.anyio
async def test_manager_rejects_total_catalog_before_connecting_later_server() -> None:
    first_client = FakeMcpClient((make_descriptor("search_places"),))
    second_client = FakeMcpClient((make_descriptor("get_forecast"),))
    clients = {
        "remote_places": first_client,
        "remote_weather": second_client,
    }
    configs = [
        make_config("remote_places", {"search_places"}),
        make_config("remote_weather", {"get_forecast"}),
    ]

    async with make_factory(clients) as factory:
        manager = McpToolManager(
            configs,
            max_total_tools=1,
            client_factory=factory,
        )

        with pytest.raises(McpToolCatalogLimitError) as exc_info:
            await manager.start()

    assert exc_info.value.code == "mcp_tool_catalog_limit"
    assert first_client.closed is True
    assert second_client.closed is False


@pytest.mark.anyio
async def test_manager_closes_server_when_catalog_exceeds_total_limit() -> None:
    client = FakeMcpClient(
        (
            make_descriptor("search_places"),
            make_descriptor("get_directions"),
        )
    )
    config = make_config(
        "remote_places",
        {"search_places", "get_directions"},
    )

    async with make_factory({"remote_places": client}) as factory:
        manager = McpToolManager(
            [config],
            max_total_tools=1,
            client_factory=factory,
        )

        with pytest.raises(McpToolCatalogLimitError):
            await manager.start()

    assert client.closed is True


def test_manager_rejects_non_positive_total_tool_limit() -> None:
    with pytest.raises(ValueError, match="max_total_tools"):
        McpToolManager([], max_total_tools=0)


@pytest.mark.anyio
async def test_manager_discovers_tools_from_real_stdio_server() -> None:
    server_path = Path(__file__).resolve().parents[1] / "fixtures" / "travel_places_mcp.py"
    config = McpServerConfig(
        server_id="travel_places",
        command=sys.executable,
        args=(str(server_path),),
        allowed_tools=frozenset({"search_places"}),
        timeout=3.0,
    )
    manager = McpToolManager([config])

    tools = await manager.start()

    assert [tool.definition.name for tool in tools] == ["mcp_travel_places_search_places"]

    await manager.aclose()

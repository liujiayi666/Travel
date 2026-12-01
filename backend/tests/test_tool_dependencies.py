import json
import sys
from pathlib import Path

import pytest
from pydantic import SecretStr, ValidationError

from app.agent.contracts import ToolCall, ToolDefinition, ToolResult
from app.agent.tools import dependencies
from app.agent.tools.mcp.manager import (
    AnyMcpServerConfig,
    StreamableHttpMcpServerConfig,
)
from app.core.config import RemoteMcpServerSettings, Settings


class FakeHttpClient:
    def __init__(self) -> None:
        self.closed = False

    async def aclose(self) -> None:
        self.closed = True


class FakeMcpTool:
    def __init__(self, name: str) -> None:
        self.parallel_safe = True
        self.definition = ToolDefinition(
            name=name,
            description=f"Fake MCP tool {name}",
            parameters={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        )

    async def execute(self, call: ToolCall) -> ToolResult:
        return ToolResult(
            call_id=call.id,
            name=self.definition.name,
            status="error",
            error_code="unused",
        )


class FakeMcpManager:
    def __init__(
        self,
        tools: tuple[FakeMcpTool, ...],
        *,
        start_error: Exception | None = None,
    ) -> None:
        self.tools = tools
        self.start_error = start_error
        self.configs: tuple[AnyMcpServerConfig, ...] = ()
        self.max_total_tools: int | None = None
        self.closed = False

    async def start(self) -> tuple[FakeMcpTool, ...]:
        if self.start_error is not None:
            raise self.start_error
        return self.tools

    async def aclose(self) -> None:
        self.closed = True


def install_fake_runtime_dependencies(
    monkeypatch: pytest.MonkeyPatch,
    *,
    tools: tuple[FakeMcpTool, ...],
    start_error: Exception | None = None,
) -> tuple[FakeHttpClient, FakeMcpManager]:
    http_client = FakeHttpClient()
    manager = FakeMcpManager(tools, start_error=start_error)

    def create_manager(
        configs: tuple[AnyMcpServerConfig, ...],
        *,
        max_total_tools: int,
    ):
        manager.configs = configs
        manager.max_total_tools = max_total_tools
        return manager

    def create_http_client(*, timeout: float) -> FakeHttpClient:
        assert timeout > 0
        return http_client

    monkeypatch.setattr(dependencies.httpx, "AsyncClient", create_http_client)
    monkeypatch.setattr(dependencies, "McpToolManager", create_manager)
    return http_client, manager


def test_create_mcp_server_configs_describes_local_stdio_server() -> None:
    configs = dependencies.create_mcp_server_configs()

    assert len(configs) == 1
    config = configs[0]
    assert config.server_id == "travel_places"
    assert config.allowed_tools == frozenset({"search_places"})
    assert config.parallel_safe_tools == frozenset({"search_places"})
    assert config.command == sys.executable
    assert Path(config.args[0]).is_file()


def make_remote_server_settings(
    server_id: str,
    token: str,
    *,
    allowed_tools: frozenset[str] = frozenset({"search_places"}),
    parallel_safe_tools: frozenset[str] = frozenset(),
) -> RemoteMcpServerSettings:
    return RemoteMcpServerSettings(
        server_id=server_id,
        url=f"https://{server_id}.example.com/mcp",
        auth_token=SecretStr(token),
        allowed_tools=allowed_tools,
        parallel_safe_tools=parallel_safe_tools,
    )


def test_create_mcp_server_configs_builds_multiple_remote_servers() -> None:
    app_settings = Settings(
        _env_file=None,
        mcp_remote_servers=(
            make_remote_server_settings(
                "remote_places",
                "places-secret",
                parallel_safe_tools=frozenset({"search_places"}),
            ),
            make_remote_server_settings(
                "remote_weather",
                "weather-secret",
                allowed_tools=frozenset({"get_forecast"}),
            ),
        ),
    )

    configs = dependencies.create_mcp_server_configs(app_settings)

    assert [config.server_id for config in configs] == [
        "travel_places",
        "remote_places",
        "remote_weather",
    ]

    places_config, weather_config = configs[1:]
    assert isinstance(places_config, StreamableHttpMcpServerConfig)
    assert isinstance(weather_config, StreamableHttpMcpServerConfig)
    assert places_config.parallel_safe_tools == frozenset({"search_places"})
    assert weather_config.parallel_safe_tools == frozenset()
    assert places_config.headers[0][0] == "Authorization"
    assert weather_config.headers[0][0] == "Authorization"
    assert places_config.headers[0][1].get_secret_value() == "Bearer places-secret"
    assert weather_config.headers[0][1].get_secret_value() == "Bearer weather-secret"
    assert "places-secret" not in repr(places_config)
    assert "weather-secret" not in repr(weather_config)


def test_settings_load_multiple_remote_servers_from_json_env(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(
        "MCP_REMOTE_SERVERS",
        json.dumps(
            [
                {
                    "server_id": "remote_places",
                    "url": "https://places.example.com/mcp",
                    "auth_token": "places-secret",
                    "allowed_tools": ["search_places"],
                    "parallel_safe_tools": ["search_places"],
                },
                {
                    "server_id": "remote_weather",
                    "url": "https://weather.example.com/mcp",
                    "auth_token": "weather-secret",
                    "allowed_tools": ["get_forecast"],
                    "parallel_safe_tools": [],
                },
            ]
        ),
    )

    app_settings = Settings(_env_file=None)

    assert [server.server_id for server in app_settings.mcp_remote_servers] == [
        "remote_places",
        "remote_weather",
    ]
    assert app_settings.mcp_remote_servers[1].auth_token.get_secret_value() == "weather-secret"


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        (
            {"allowed_tools": frozenset()},
            "allowed_tools must not be empty",
        ),
        (
            {
                "allowed_tools": frozenset({"search_places"}),
                "parallel_safe_tools": frozenset({"write_places"}),
            },
            "parallel_safe_tools must be a subset of allowed_tools",
        ),
        (
            {
                "server_id": "remote-places",
                "allowed_tools": frozenset({"search_places"}),
            },
            "String should match pattern",
        ),
        (
            {
                "auth_token": SecretStr("contains whitespace"),
                "allowed_tools": frozenset({"search_places"}),
            },
            "auth_token must be a non-blank bearer token",
        ),
        (
            {
                "unexpected_field": "value",
                "allowed_tools": frozenset({"search_places"}),
            },
            "Extra inputs are not permitted",
        ),
    ],
)
def test_remote_mcp_settings_reject_invalid_policy(
    overrides: dict[str, object],
    message: str,
) -> None:
    values: dict[str, object] = {
        "server_id": "remote_places",
        "url": "https://places.example.com/mcp",
        "auth_token": SecretStr("places-secret"),
        "allowed_tools": frozenset({"search_places"}),
        **overrides,
    }

    with pytest.raises(ValidationError, match=message):
        RemoteMcpServerSettings(**values)


def test_settings_reject_duplicate_and_excessive_remote_servers() -> None:
    duplicate = make_remote_server_settings("remote_places", "first-secret")

    with pytest.raises(
        ValidationError,
        match="remote MCP server_id values must be unique",
    ):
        Settings(
            _env_file=None,
            mcp_remote_servers=(duplicate, duplicate),
        )

    with pytest.raises(
        ValidationError,
        match="too many remote MCP servers are configured",
    ):
        Settings(
            _env_file=None,
            mcp_max_remote_servers=1,
            mcp_remote_servers=(
                make_remote_server_settings("remote_places", "places-secret"),
                make_remote_server_settings("remote_weather", "weather-secret"),
            ),
        )


@pytest.mark.anyio
async def test_create_tool_runtime_combines_native_and_mcp_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http_client, manager = install_fake_runtime_dependencies(
        monkeypatch,
        tools=(FakeMcpTool("mcp_travel_places_search_places"),),
    )

    runtime = await dependencies.create_tool_runtime()

    assert [definition.name for definition in runtime.registry.definitions] == [
        "get_weather",
        "mcp_travel_places_search_places",
    ]
    assert runtime.client is http_client
    assert runtime.mcp_manager is manager
    assert manager.configs == dependencies.create_mcp_server_configs()
    assert manager.max_total_tools == dependencies.settings.mcp_max_total_tools


@pytest.mark.anyio
async def test_create_tool_runtime_closes_resources_when_registry_rejects_duplicate(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http_client, manager = install_fake_runtime_dependencies(
        monkeypatch,
        tools=(FakeMcpTool("get_weather"),),
    )

    with pytest.raises(ValueError, match="duplicate tool"):
        await dependencies.create_tool_runtime()

    assert manager.closed is True
    assert http_client.closed is True


@pytest.mark.anyio
async def test_create_tool_runtime_closes_resources_when_mcp_start_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    http_client, manager = install_fake_runtime_dependencies(
        monkeypatch,
        tools=(),
        start_error=RuntimeError("MCP startup failed"),
    )

    with pytest.raises(RuntimeError, match="MCP startup failed"):
        await dependencies.create_tool_runtime()

    assert manager.closed is True
    assert http_client.closed is True


def test_settings_reject_mcp_timeout_and_catalog_limits_outside_tool_budget() -> None:
    with pytest.raises(ValidationError, match="mcp_timeout must not exceed tool_timeout"):
        Settings(tool_timeout=25, mcp_timeout=26)

    with pytest.raises(ValidationError):
        Settings(mcp_max_tool_pages=0)

    with pytest.raises(ValidationError):
        Settings(mcp_max_tools=0)

    with pytest.raises(ValidationError):
        Settings(mcp_max_remote_servers=0)

    with pytest.raises(ValidationError):
        Settings(mcp_max_total_tools=0)

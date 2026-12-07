import pytest
from pydantic import ValidationError

from app.agent.contracts import ToolCall, ToolDefinition, ToolResult
from app.agent.tools import dependencies
from app.agent.tools.mcp.config_loader import BUILTIN_MCP_CONFIG_PATH
from app.agent.tools.mcp.manager import AnyMcpServerConfig, McpServerConfig
from app.core.config import Settings


@pytest.fixture(autouse=True)
def configure_amap_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AMAP_MAPS_API_KEY", "test-amap-key")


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


def test_create_mcp_server_configs_describes_amap_stdio_server() -> None:
    configs = dependencies.create_mcp_server_configs()

    assert len(configs) == 1
    config = configs[0]
    assert isinstance(config, McpServerConfig)
    assert config.server_id == "amap"
    assert config.command == "node"
    assert config.args == (
        str(
            BUILTIN_MCP_CONFIG_PATH.parents[2]
            / "mcp-runtime"
            / "npm"
            / "node_modules"
            / "@amap"
            / "amap-maps-mcp-server"
            / "build"
            / "index.js"
        ),
    )
    assert config.text_json_tools == config.allowed_tools
    assert config.env == (("AMAP_MAPS_API_KEY", config.env[0][1]),)
    assert config.env[0][1].get_secret_value() == "test-amap-key"
    assert config.allowed_tools == frozenset(
        {
            "maps_geo",
            "maps_regeocode",
            "maps_text_search",
            "maps_search_detail",
            "maps_around_search",
            "maps_direction_driving",
            "maps_direction_walking",
            "maps_direction_transit_integrated",
            "maps_bicycling",
            "maps_distance",
            "maps_weather",
        }
    )
    assert config.parallel_safe_tools == frozenset()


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

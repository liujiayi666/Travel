import sys
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import Request
from pydantic import SecretStr

from app.agent.tools.mcp.manager import (
    AnyMcpServerConfig,
    McpServerConfig,
    McpToolManager,
    StreamableHttpMcpServerConfig,
)
from app.agent.tools.registry import ToolRegistry
from app.agent.tools.travel.weather import OpenMeteoWeatherClient, WeatherTool
from app.core.config import Settings, settings

BACKEND_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class ToolRuntime:
    registry: ToolRegistry
    client: httpx.AsyncClient
    mcp_manager: McpToolManager


def create_mcp_server_configs(
    app_settings: Settings | None = None,
) -> tuple[AnyMcpServerConfig, ...]:
    current_settings = app_settings or settings
    configs: list[AnyMcpServerConfig] = [
        McpServerConfig(
            server_id="travel_places",
            command=sys.executable,
            args=(str(BACKEND_ROOT / "mcp_servers" / "travel_places" / "server.py"),),
            allowed_tools=frozenset({"search_places"}),
            parallel_safe_tools=frozenset({"search_places"}),
            timeout=current_settings.mcp_timeout,
            max_tool_pages=current_settings.mcp_max_tool_pages,
            max_tools=current_settings.mcp_max_tools,
        )
    ]
    for remote_server in current_settings.mcp_remote_servers:
        configs.append(
            StreamableHttpMcpServerConfig(
                server_id=remote_server.server_id,
                url=remote_server.url,
                allowed_tools=remote_server.allowed_tools,
                parallel_safe_tools=remote_server.parallel_safe_tools,
                timeout=current_settings.mcp_timeout,
                max_tool_pages=current_settings.mcp_max_tool_pages,
                max_tools=current_settings.mcp_max_tools,
                max_sse_event_bytes=(remote_server.max_sse_event_bytes),
                headers=(
                    (
                        "Authorization",
                        SecretStr(f"Bearer {remote_server.auth_token.get_secret_value()}"),
                    ),
                ),
            )
        )

    return tuple(configs)


async def create_tool_runtime() -> ToolRuntime:
    client = httpx.AsyncClient(timeout=settings.tool_request_timeout)  # 单次http 请求的超时
    weather_tool = WeatherTool(
        OpenMeteoWeatherClient(
            client,
            request_timeout=settings.tool_request_timeout,
            max_attempts=settings.tool_max_attempts,
            retry_base_delay=settings.tool_retry_base_delay,
        ),
        timeout=settings.tool_timeout,  # 整体工具执行的超时时间
    )

    mcp_manager = McpToolManager(
        create_mcp_server_configs(), max_total_tools=settings.mcp_max_total_tools
    )
    try:
        mcp_tools = await mcp_manager.start()
        registry = ToolRegistry([weather_tool, *mcp_tools])
    except BaseException:
        # Registry construction can fail after the MCP manager has started.
        try:
            await mcp_manager.aclose()
        finally:
            await client.aclose()
        raise

    return ToolRuntime(
        registry=registry,
        client=client,
        mcp_manager=mcp_manager,
    )


def get_tool_registry(request: Request) -> ToolRegistry:
    runtime = getattr(request.app.state, "tool_runtime", None)

    if runtime is None:
        raise RuntimeError("Tool runtime is not initialized")
    return runtime.registry

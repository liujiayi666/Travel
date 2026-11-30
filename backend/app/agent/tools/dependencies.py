import sys
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import Request

from app.agent.tools.mcp.manager import McpServerConfig, McpToolManager
from app.agent.tools.registry import ToolRegistry
from app.agent.tools.travel.weather import OpenMeteoWeatherClient, WeatherTool
from app.core.config import settings

BACKEND_ROOT = Path(__file__).resolve().parents[3]


@dataclass(frozen=True)
class ToolRuntime:
    registry: ToolRegistry
    client: httpx.AsyncClient
    mcp_manager: McpToolManager


def create_mcp_server_configs() -> tuple[McpServerConfig, ...]:
    return (
        McpServerConfig(
            server_id="travel_places",
            command=sys.executable,
            args=(str(BACKEND_ROOT / "mcp_servers" / "travel_places" / "server.py"),),
            allowed_tools=frozenset({"search_places"}),
            parallel_safe_tools=frozenset({"search_places"}),
            timeout=settings.mcp_timeout,
            max_tool_pages=settings.mcp_max_tool_pages,
            max_tools=settings.mcp_max_tools,
        ),
    )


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

    mcp_manager = McpToolManager(create_mcp_server_configs())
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

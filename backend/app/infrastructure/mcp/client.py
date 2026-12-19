import os
import shutil
from pathlib import Path
from typing import Any

from fastmcp.client.group import ClientGroup
from langchain.mcp import MCPAdapter
from langchain_core.tools import BaseTool

from app.core.config import Settings, settings

BACKEND_ROOT = Path(__file__).resolve().parents[3]
CONCIERGE_MCP_ALLOWED_TOOLS = frozenset(
    {
        "amap_maps_geo",
        "amap_maps_text_search",
        "amap_maps_search_detail",
    }
)
MCP_RUNTIME_DIR = BACKEND_ROOT / "mcp-runtime" / "npm"


def build_mcp_env(api_key: str) -> dict[str, str]:
    env = {
        "AMAP_MAPS_API_KEY": api_key,
    }

    # 保留 Node.js / npm 运行需要的环境变量
    for name in (
        "PATH",
        "HOME",
        "USERPROFILE",
        "SystemRoot",
        "APPDATA",
        "LOCALAPPDATA",
        "TEMP",
        "TMP",
    ):
        value = os.environ.get(name)
        if value:
            env[name] = value

    return env


def build_mcp_config(config: Settings) -> dict[str, Any]:
    servers: dict[str, Any] = {}

    if config.amap_maps_api_key is not None:
        npx_path = shutil.which("npx")

        if npx_path is None:
            raise RuntimeError("npx not found. Please install Node.js and ensure npx is in PATH.")

        servers["amap"] = {
            "command": npx_path,
            "args": [
                "-y",
                "@amap/amap-maps-mcp-server",
            ],
            "cwd": str(MCP_RUNTIME_DIR),
            "env": build_mcp_env(config.amap_maps_api_key.get_secret_value()),
        }

    return {"mcpServers": servers}


def filter_concierge_mcp_tools(
    tools: list[BaseTool],
) -> tuple[BaseTool, ...]:
    return tuple(tool for tool in tools if tool.name in CONCIERGE_MCP_ALLOWED_TOOLS)


async def load_concierge_mcp_tools(
    config: Settings | None = None,
) -> tuple[BaseTool, ...]:
    current_config = config or settings
    mcp_config = build_mcp_config(current_config)

    if not mcp_config["mcpServers"]:
        return ()
    group = ClientGroup.from_config(mcp_config)
    async with MCPAdapter(group) as adapter:
        discovered_tools = await adapter.list_tools()

    return filter_concierge_mcp_tools(discovered_tools)

from types import SimpleNamespace
from typing import cast

import pytest
from langchain_core.tools import BaseTool
from pydantic import SecretStr

from app.core.config import Settings
from app.infrastructure.mcp import client as mcp_client


def test_build_mcp_config_uses_official_npx_entrypoint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        mcp_client.shutil,
        "which",
        lambda command: "/usr/local/bin/npx" if command == "npx" else None,
    )
    config = mcp_client.build_mcp_config(
        Settings(
            amap_maps_api_key=SecretStr("test-amap-key"),
        )
    )

    server = config["mcpServers"]["amap"]
    assert server["command"] == "/usr/local/bin/npx"
    assert server["args"] == [
        "-y",
        "@amap/amap-maps-mcp-server",
    ]
    assert server["cwd"] == str(mcp_client.MCP_RUNTIME_DIR)
    assert server["env"]["AMAP_MAPS_API_KEY"] == "test-amap-key"
    assert all("node_modules" not in argument for argument in server["args"])


def test_filter_concierge_mcp_tools_keeps_only_allowlisted_names() -> None:
    allowed = SimpleNamespace(name="amap_maps_text_search")
    filtered = SimpleNamespace(name="amap_maps_direction_driving")

    result = mcp_client.filter_concierge_mcp_tools(
        cast(
            list[BaseTool],
            [allowed, filtered],
        )
    )

    assert result == (allowed,)

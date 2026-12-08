import sys
from pathlib import Path
from textwrap import dedent
from typing import Any

import pytest
from pydantic import ValidationError

from app.agent.tools.mcp.config_loader import load_builtin_mcp_configs
from app.agent.tools.mcp.manager import (
    McpServerConfig,
    StreamableHttpMcpServerConfig,
)
from app.core.config import Settings


def write_yaml(tmp_path: Path, content: str) -> Path:
    config_path = tmp_path / "builtin.yaml"
    config_path.write_text(dedent(content), encoding="utf-8")
    return config_path


def write_node_entrypoint(tmp_path: Path) -> Path:
    entrypoint = (
        tmp_path
        / "mcp-runtime"
        / "npm"
        / "node_modules"
        / "@amap"
        / "amap-maps-mcp-server"
        / "build"
        / "index.js"
    )
    entrypoint.parent.mkdir(parents=True)
    entrypoint.write_text("// fixture\n", encoding="utf-8")
    return entrypoint


def make_settings(**overrides: Any) -> Settings:
    return Settings(**overrides)


def test_load_builtin_config_builds_stdio_server(tmp_path: Path) -> None:
    entrypoint = tmp_path / "mcp_servers" / "places.py"
    entrypoint.parent.mkdir(parents=True)
    entrypoint.write_text("# fixture\n", encoding="utf-8")
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          travel_places:
            enabled: true
            transport: stdio
            entrypoint: mcp_servers/places.py
            allowed_tools:
              - search_places
            parallel_safe_tools:
              - search_places
        """,
    )

    configs = load_builtin_mcp_configs(
        config_path=config_path,
        backend_root=tmp_path,
        app_settings=make_settings(),
        environment={},
    )

    assert len(configs) == 1
    config = configs[0]
    assert isinstance(config, McpServerConfig)
    assert config.server_id == "travel_places"
    assert config.command == sys.executable
    assert config.args == (str(entrypoint.resolve()),)
    assert config.allowed_tools == frozenset({"search_places"})
    assert config.parallel_safe_tools == frozenset({"search_places"})


def test_load_builtin_config_builds_node_server_with_env_allowlist(
    tmp_path: Path,
) -> None:
    entrypoint = write_node_entrypoint(tmp_path)
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          amap:
            transport: stdio
            command: node
            entrypoint: mcp-runtime/npm/node_modules/@amap/amap-maps-mcp-server/build/index.js
            env_from:
              - AMAP_MAPS_API_KEY
            allowed_tools:
              - maps_geo
              - maps_text_search
            text_json_tools:
              - maps_geo
              - maps_text_search
            parallel_safe_tools: []
        """,
    )

    configs = load_builtin_mcp_configs(
        config_path=config_path,
        backend_root=tmp_path,
        app_settings=make_settings(),
        environment={
            "AMAP_MAPS_API_KEY": "amap-secret",
            "UNRELATED_SECRET": "must-not-leak",
        },
    )

    assert len(configs) == 1
    config = configs[0]
    assert isinstance(config, McpServerConfig)
    assert config.server_id == "amap"
    assert config.command == "node"
    assert config.args == (str(entrypoint.resolve()),)
    assert config.text_json_tools == frozenset({"maps_geo", "maps_text_search"})
    assert config.env == (("AMAP_MAPS_API_KEY", config.env[0][1]),)
    assert config.env[0][1].get_secret_value() == "amap-secret"
    assert "amap-secret" not in repr(config)
    assert "must-not-leak" not in repr(config)


def test_load_builtin_config_rejects_missing_stdio_env(
    tmp_path: Path,
) -> None:
    write_node_entrypoint(tmp_path)
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          amap:
            transport: stdio
            command: node
            entrypoint: mcp-runtime/npm/node_modules/@amap/amap-maps-mcp-server/build/index.js
            env_from:
              - AMAP_MAPS_API_KEY
            allowed_tools:
              - maps_geo
        """,
    )

    with pytest.raises(
        ValueError,
        match="MCP environment variable is not configured: AMAP_MAPS_API_KEY",
    ):
        load_builtin_mcp_configs(
            config_path=config_path,
            backend_root=tmp_path,
            app_settings=make_settings(),
            environment={},
        )


def test_load_builtin_config_resolves_stdio_env_from_dotenv(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("AMAP_MAPS_API_KEY", raising=False)

    write_node_entrypoint(tmp_path)
    (tmp_path / ".env").write_text(
        "AMAP_MAPS_API_KEY=dotenv-secret\n",
        encoding="utf-8",
    )
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          amap:
            transport: stdio
            command: node
            entrypoint: mcp-runtime/npm/node_modules/@amap/amap-maps-mcp-server/build/index.js
            env_from:
              - AMAP_MAPS_API_KEY
            allowed_tools:
              - maps_geo
        """,
    )

    configs = load_builtin_mcp_configs(
        config_path=config_path,
        backend_root=tmp_path,
        app_settings=make_settings(),
    )

    config = configs[0]
    assert isinstance(config, McpServerConfig)
    assert config.env[0][1].get_secret_value() == "dotenv-secret"


def test_load_builtin_config_builds_remote_servers_with_own_tokens(
    tmp_path: Path,
) -> None:
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          remote_places:
            transport: streamable_http
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN
            allowed_tools:
              - search_places
            parallel_safe_tools:
              - search_places
          remote_weather:
            transport: streamable_http
            url: https://weather.example.com/mcp
            token_env: MCP_REMOTE_WEATHER_TOKEN
            allowed_tools:
              - get_weather
        """,
    )

    configs = load_builtin_mcp_configs(
        config_path=config_path,
        backend_root=tmp_path,
        app_settings=make_settings(),
        environment={
            "MCP_REMOTE_PLACES_TOKEN": "places-secret",
            "MCP_REMOTE_WEATHER_TOKEN": "weather-secret",
        },
    )

    assert [config.server_id for config in configs] == [
        "remote_places",
        "remote_weather",
    ]
    places, weather = configs
    assert isinstance(places, StreamableHttpMcpServerConfig)
    assert isinstance(weather, StreamableHttpMcpServerConfig)
    assert places.headers[0][1].get_secret_value() == "Bearer places-secret"
    assert weather.headers[0][1].get_secret_value() == "Bearer weather-secret"
    assert "places-secret" not in repr(places)
    assert "weather-secret" not in repr(weather)


def test_load_builtin_config_skips_disabled_remote_without_token(
    tmp_path: Path,
) -> None:
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          remote_weather:
            enabled: false
            transport: streamable_http
            url: https://weather.example.com/mcp
            token_env: MCP_REMOTE_WEATHER_TOKEN
            allowed_tools:
              - get_weather
        """,
    )

    configs = load_builtin_mcp_configs(
        config_path=config_path,
        backend_root=tmp_path,
        app_settings=make_settings(),
        environment={},
    )

    assert configs == ()


def test_load_builtin_config_rejects_missing_token_env(tmp_path: Path) -> None:
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          remote_places:
            transport: streamable_http
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN
            allowed_tools:
              - search_places
        """,
    )

    with pytest.raises(
        ValueError,
        match="MCP credential is not configured for server: remote_places",
    ):
        load_builtin_mcp_configs(
            config_path=config_path,
            backend_root=tmp_path,
            app_settings=make_settings(),
            environment={},
        )


def test_load_builtin_config_rejects_shared_token_env(tmp_path: Path) -> None:
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          remote_places:
            transport: streamable_http
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_TOKEN
            allowed_tools:
              - search_places
          remote_weather:
            transport: streamable_http
            url: https://weather.example.com/mcp
            token_env: MCP_REMOTE_TOKEN
            allowed_tools:
              - get_weather
        """,
    )

    with pytest.raises(
        ValidationError,
        match="each remote MCP server must reference a unique token_env",
    ):
        load_builtin_mcp_configs(
            config_path=config_path,
            backend_root=tmp_path,
            app_settings=make_settings(),
            environment={"MCP_REMOTE_TOKEN": "shared-secret"},
        )


def test_load_builtin_config_rejects_duplicate_yaml_key(tmp_path: Path) -> None:
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          remote_places:
            transport: streamable_http
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN
            allowed_tools:
              - search_places
          remote_places:
            transport: streamable_http
            url: https://places-two.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN_TWO
            allowed_tools:
              - search_places
        """,
    )

    with pytest.raises(ValueError, match="Invalid built-in MCP YAML"):
        load_builtin_mcp_configs(
            config_path=config_path,
            backend_root=tmp_path,
            app_settings=make_settings(),
            environment={},
        )


def test_load_builtin_config_rejects_stdio_path_outside_root(
    tmp_path: Path,
) -> None:
    outside_entrypoint = tmp_path.parent / "outside.py"
    outside_entrypoint.write_text("# outside\n", encoding="utf-8")
    backend_root = tmp_path / "backend"
    backend_root.mkdir()
    config_path = write_yaml(
        backend_root,
        """
        servers:
          travel_places:
            transport: stdio
            entrypoint: ../outside.py
            allowed_tools:
              - search_places
        """,
    )

    with pytest.raises(
        ValueError,
        match="Invalid stdio entrypoint for MCP server: travel_places",
    ):
        load_builtin_mcp_configs(
            config_path=config_path,
            backend_root=backend_root,
            app_settings=make_settings(),
            environment={},
        )


@pytest.mark.parametrize(
    ("server_config", "message"),
    [
        (
            """
            transport: sse
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN
            allowed_tools: [search_places]
            """,
            "transport",
        ),
        (
            """
            transport: streamable_http
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN
            allowed_tools: [search_places]
            unexpected: value
            """,
            "Extra inputs are not permitted",
        ),
        (
            """
            transport: streamable_http
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN
            allowed_tools: [search_places]
            parallel_safe_tools: [write_places]
            """,
            "parallel_safe_tools must be a subset of allowed_tools",
        ),
        (
            """
            transport: stdio
            command: npx
            args: ["-y", "@amap/amap-maps-mcp-server@0.0.8"]
            allowed_tools: [maps_geo]
            """,
            "command",
        ),
    ],
)
def test_load_builtin_config_rejects_invalid_schema(
    tmp_path: Path,
    server_config: str,
    message: str,
) -> None:
    config_path = write_yaml(
        tmp_path,
        "servers:\n  remote_places:\n" + dedent(server_config).replace("\n", "\n    "),
    )

    with pytest.raises(ValidationError, match=message):
        load_builtin_mcp_configs(
            config_path=config_path,
            backend_root=tmp_path,
            app_settings=make_settings(),
            environment={"MCP_REMOTE_PLACES_TOKEN": "places-secret"},
        )


def test_load_builtin_config_enforces_remote_server_limit(
    tmp_path: Path,
) -> None:
    config_path = write_yaml(
        tmp_path,
        """
        servers:
          remote_places:
            transport: streamable_http
            url: https://places.example.com/mcp
            token_env: MCP_REMOTE_PLACES_TOKEN
            allowed_tools:
              - search_places
          remote_weather:
            transport: streamable_http
            url: https://weather.example.com/mcp
            token_env: MCP_REMOTE_WEATHER_TOKEN
            allowed_tools:
              - get_weather
        """,
    )

    with pytest.raises(
        ValueError,
        match="too many remote MCP servers are configured",
    ):
        load_builtin_mcp_configs(
            config_path=config_path,
            backend_root=tmp_path,
            app_settings=make_settings(mcp_max_remote_servers=1),
            environment={
                "MCP_REMOTE_PLACES_TOKEN": "places-secret",
                "MCP_REMOTE_WEATHER_TOKEN": "weather-secret",
            },
        )

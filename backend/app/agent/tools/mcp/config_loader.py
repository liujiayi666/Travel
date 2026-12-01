import os
import re
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Literal, Self

import yaml
from dotenv import dotenv_values
from pydantic import BaseModel, ConfigDict, Field, SecretStr, model_validator

from app.agent.tools.mcp.manager import (
    AnyMcpServerConfig,
    McpServerConfig,
    StreamableHttpMcpServerConfig,
)
from app.core.config import Settings, settings

BACKEND_ROOT = Path(__file__).resolve().parents[4]
BUILTIN_MCP_CONFIG_PATH = BACKEND_ROOT / "config" / "mcp" / "builtin.yaml"
SERVER_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


class _BuiltinMcpServerBase(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    enabled: bool = True
    allowed_tools: frozenset[str]
    parallel_safe_tools: frozenset[str] = frozenset()
    text_json_tools: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def validate_policy(self) -> Self:
        if not self.allowed_tools:
            raise ValueError("allowed_tools must not be empty")

        unsafe_parallel_tools = self.parallel_safe_tools - self.allowed_tools
        if unsafe_parallel_tools:
            raise ValueError("parallel_safe_tools must be a subset of allowed_tools")

        unsafe_text_json_tools = self.text_json_tools - self.allowed_tools
        if unsafe_text_json_tools:
            raise ValueError("text_json_tools must be a subset of allowed_tools")

        return self


class BuiltinStdioMcpServerSettings(_BuiltinMcpServerBase):
    transport: Literal["stdio"]
    command: Literal["python", "npx"] = "python"
    entrypoint: str | None = None
    args: tuple[str, ...] = ()
    env_from: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def validate_stdio_runner(self) -> Self:
        if self.command == "python":
            if self.entrypoint is None:
                raise ValueError("python MCP runner requires entrypoint")
        elif self.entrypoint is not None:
            raise ValueError("npx MCP runner must not define entrypoint")

        if self.command == "npx" and not self.args:
            raise ValueError("npx MCP runner requires args")

        for env_name in self.env_from:
            if re.fullmatch(r"[A-Z_][A-Z0-9_]*", env_name) is None:
                raise ValueError("invalid MCP env name")

        return self


class BuiltinStreamableHttpMcpServerSettings(_BuiltinMcpServerBase):
    transport: Literal["streamable_http"]
    url: str = Field(min_length=1)
    token_env: str = Field(
        pattern=r"^[A-Z][A-Z0-9_]{0,127}$",
    )
    max_sse_event_bytes: int = Field(
        default=1_048_576,
        ge=1,
        le=4_194_304,
    )


type BuiltinMcpServerSettings = Annotated[
    BuiltinStdioMcpServerSettings | BuiltinStreamableHttpMcpServerSettings,
    Field(discriminator="transport"),
]


class BuiltinMcpConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    servers: dict[str, BuiltinMcpServerSettings] = Field(
        default_factory=dict,
    )

    @model_validator(mode="after")
    def validate_server_ids(self) -> Self:
        for server_id in self.servers:
            if SERVER_ID_PATTERN.fullmatch(server_id) is None:
                raise ValueError(f"Invalid built-in MCP server_id: {server_id}")
        return self

    @model_validator(mode="after")
    def validate_unique_credential_references(self) -> Self:
        token_envs = [
            server.token_env
            for server in self.servers.values()
            if isinstance(server, BuiltinStreamableHttpMcpServerSettings)
        ]

        if len(token_envs) != len(set(token_envs)):
            raise ValueError("each remote MCP server must reference a unique token_env")

        return self


class _UniqueKeySafeLoader(yaml.SafeLoader):
    pass


def _construct_unique_mapping(
    loader: _UniqueKeySafeLoader,
    node: yaml.MappingNode,
    deep: bool = False,
) -> dict[object, object]:
    mapping: dict[object, object] = {}

    for key_node, value_node in node.value:
        key = loader.construct_object(key_node, deep=deep)
        if key in mapping:
            raise ValueError("Duplicate key in built-in MCP YAML")

        mapping[key] = loader.construct_object(
            value_node,
            deep=deep,
        )

    return mapping


_UniqueKeySafeLoader.add_constructor(
    yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG,
    _construct_unique_mapping,
)


def load_builtin_mcp_configs(
    *,
    config_path: Path = BUILTIN_MCP_CONFIG_PATH,
    app_settings: Settings | None = None,
    environment: Mapping[str, str] | None = None,
    backend_root: Path = BACKEND_ROOT,
) -> tuple[AnyMcpServerConfig, ...]:
    current_settings = app_settings or settings
    resolved_backend_root = backend_root.resolve()
    if environment is None:
        dotenv_environment = {
            name: value
            for name, value in dotenv_values(
                resolved_backend_root / ".env",
            ).items()
            if value is not None
        }
        current_environment: Mapping[str, str] = {
            **dotenv_environment,
            **os.environ,
        }
    else:
        current_environment = environment

    try:
        text = config_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise ValueError("Unable to read built-in MCP config") from exc

    try:
        raw_config = yaml.load(
            text,
            Loader=_UniqueKeySafeLoader,
        )
    except (yaml.YAMLError, ValueError) as exc:
        raise ValueError("Invalid built-in MCP YAML") from exc

    parsed = BuiltinMcpConfig.model_validate(raw_config or {})
    enabled_remote_servers = [
        server
        for server in parsed.servers.values()
        if server.enabled and isinstance(server, BuiltinStreamableHttpMcpServerSettings)
    ]

    if len(enabled_remote_servers) > current_settings.mcp_max_remote_servers:
        raise ValueError("too many remote MCP servers are configured")

    configs: list[AnyMcpServerConfig] = []

    for server_id, server in parsed.servers.items():
        if not server.enabled:
            continue

        if isinstance(server, BuiltinStdioMcpServerSettings):
            if server.command == "python":
                if server.entrypoint is None:
                    raise ValueError(f"Invalid stdio entrypoint for MCP server: {server_id}")
                entrypoint = (resolved_backend_root / server.entrypoint).resolve()

                if not entrypoint.is_relative_to(resolved_backend_root) or not entrypoint.is_file():
                    raise ValueError(f"Invalid stdio entrypoint for MCP server: {server_id}")

                command = sys.executable
                command_args = (str(entrypoint), *server.args)
            else:
                command = "npx"
                command_args = server.args

            env_pairs: list[tuple[str, SecretStr]] = []
            for env_name in sorted(server.env_from):
                env_value = current_environment.get(env_name)
                if (
                    env_value is None
                    or not env_value
                    or env_value.strip() != env_value
                    or "\r" in env_value
                    or "\n" in env_value
                    or "\x00" in env_value
                ):
                    raise ValueError(f"MCP environment variable is not configured: {env_name}")
                env_pairs.append((env_name, SecretStr(env_value)))

            configs.append(
                McpServerConfig(
                    server_id=server_id,
                    command=command,
                    args=command_args,
                    env=tuple(env_pairs),
                    allowed_tools=server.allowed_tools,
                    parallel_safe_tools=server.parallel_safe_tools,
                    text_json_tools=server.text_json_tools,
                    timeout=current_settings.mcp_timeout,
                    max_tool_pages=(current_settings.mcp_max_tool_pages),
                    max_tools=current_settings.mcp_max_tools,
                )
            )
            continue

        auth_token = current_environment.get(server.token_env)
        if (
            auth_token is None
            or not auth_token
            or auth_token.strip() != auth_token
            or any(character.isspace() for character in auth_token)
        ):
            raise ValueError(f"MCP credential is not configured for server: {server_id}")

        configs.append(
            StreamableHttpMcpServerConfig(
                server_id=server_id,
                url=server.url,
                allowed_tools=server.allowed_tools,
                parallel_safe_tools=server.parallel_safe_tools,
                text_json_tools=server.text_json_tools,
                timeout=current_settings.mcp_timeout,
                max_tool_pages=(current_settings.mcp_max_tool_pages),
                max_tools=current_settings.mcp_max_tools,
                max_sse_event_bytes=server.max_sse_event_bytes,
                headers=(
                    (
                        "Authorization",
                        SecretStr(f"Bearer {auth_token}"),
                    ),
                ),
            )
        )

    return tuple(configs)

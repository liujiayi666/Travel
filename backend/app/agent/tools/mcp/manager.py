import asyncio
import re
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from urllib.parse import urlsplit

import httpx2
from mcp import Client as SdkClient
from mcp import MCPError, StdioServerParameters
from mcp.client.streamable_http import streamable_http_client
from pydantic import SecretStr

from app.agent.tools.base import Tool
from app.agent.tools.errors import (
    McpConnectionError,
    McpInvalidToolDefinitionError,
    McpToolCatalogLimitError,
    ToolError,
    ToolTimeoutError,
)
from app.agent.tools.mcp.adapter import McpToolAdapter
from app.agent.tools.mcp.client import McpClient, McpToolDescriptor, SdkMcpClient


@dataclass(frozen=True, kw_only=True)
class McpServerPolicy:
    server_id: str
    allowed_tools: frozenset[str]
    timeout: float
    max_tool_pages: int = 10
    max_tools: int = 10
    parallel_safe_tools: frozenset[str] = frozenset()
    text_json_tools: frozenset[str] = frozenset()


@dataclass(frozen=True, kw_only=True)
class McpServerConfig(McpServerPolicy):
    command: str
    args: tuple[str, ...]
    env: tuple[tuple[str, SecretStr], ...] = ()

    def __post_init__(self) -> None:
        env_names: set[str] = set()

        for name, value in self.env:
            if re.fullmatch(r"[A-Z_][A-Z0-9_]*", name) is None or name in env_names:
                raise ValueError("MCP env names must be unique uppercase identifiers")

            env_names.add(name)
            env_value = value.get_secret_value()
            if (
                not env_value
                or env_value.strip() != env_value
                or "\r" in env_value
                or "\n" in env_value
                or "\x00" in env_value
            ):
                raise ValueError("MCP env values must be non-empty and single-line")


@dataclass(frozen=True, kw_only=True)
class StreamableHttpMcpServerConfig(McpServerPolicy):
    url: str
    max_sse_event_bytes: int = 1_048_576
    headers: tuple[tuple[str, SecretStr], ...] = ()

    def __post_init__(self) -> None:
        parsed = urlsplit(self.url)

        if parsed.scheme not in ("http", "https"):
            raise ValueError("MCP URL must use http or https")
        if parsed.hostname is None:
            raise ValueError("MCP URL must include a hostname")
        if parsed.username is not None or parsed.password is not None:
            raise ValueError("MCP URL must not contain credentials")

        is_loopback = parsed.hostname in {
            "localhost",
            "127.0.0.1",
            "::1",
        }
        if parsed.scheme == "http" and not is_loopback:
            raise ValueError("non-local MCP URLs must use https")
        if self.max_sse_event_bytes < 1:
            raise ValueError("max_sse_event_bytes must be positive")
        if self.timeout <= 0:
            raise ValueError("timeout must be positive")

        header_names: set[str] = set()

        for name, value in self.headers:
            normalized_name = name.casefold()

            if (
                not name
                or not name.isascii()
                or normalized_name in header_names
                or any(character.isspace() or character in ":\r\n" for character in name)
            ):
                raise ValueError("MCP headers must have unique valid HTTP names")

            header_names.add(normalized_name)
            header_value = value.get_secret_value()

            if (
                not header_value
                or header_value.strip() != header_value
                or "\r" in header_value
                or "\n" in header_value
                or "\x00" in header_value
            ):
                raise ValueError("MCP header values must be non-empty and single-line")


type AnyMcpServerConfig = McpServerConfig | StreamableHttpMcpServerConfig


type McpClientFactory = Callable[
    [AnyMcpServerConfig],
    AbstractAsyncContextManager[McpClient],
]


def _exception_group_contains(
    exc: BaseException,
    exception_types: tuple[type[BaseException], ...],
) -> bool:
    if isinstance(exc, exception_types):
        return True
    if isinstance(exc, BaseExceptionGroup):
        return any(_exception_group_contains(child, exception_types) for child in exc.exceptions)
    return False


@asynccontextmanager
async def connect_stdio_client(
    config: McpServerConfig,
) -> AsyncGenerator[McpClient]:
    env = {name: value.get_secret_value() for name, value in config.env}
    parameters = StdioServerParameters(
        command=config.command,
        args=list(config.args),
        env=env or None,
    )

    async with SdkClient(  # mp sdk client
        parameters,
        read_timeout_seconds=config.timeout,
    ) as sdk_client:
        yield SdkMcpClient(  # 自己加工的client
            sdk_client,
            timeout=config.timeout,
            max_tool_pages=config.max_tool_pages,
            max_tools=config.max_tools,
        )


@asynccontextmanager
async def connect_streamable_http_client(
    config: StreamableHttpMcpServerConfig,
) -> AsyncGenerator[McpClient]:
    headers = {name: value.get_secret_value() for name, value in config.headers}
    failure: BaseException | None = None

    try:
        async with httpx2.AsyncClient(
            headers=headers,
            timeout=httpx2.Timeout(config.timeout),
            follow_redirects=False,
        ) as http_client:
            transport = streamable_http_client(
                config.url,
                http_client=http_client,
                terminate_on_close=True,
                max_sse_event_size=config.max_sse_event_bytes,
            )

            async with SdkClient(
                transport,
                read_timeout_seconds=config.timeout,
            ) as sdk_client:
                yield SdkMcpClient(
                    sdk_client,
                    timeout=config.timeout,
                    max_tool_pages=config.max_tool_pages,
                    max_tools=config.max_tools,
                )
    except ToolError:
        raise
    except BaseExceptionGroup as exc:
        if _exception_group_contains(
            exc,
            (asyncio.CancelledError,),
        ):
            failure = asyncio.CancelledError()
        elif _exception_group_contains(
            exc,
            (TimeoutError, httpx2.TimeoutException),
        ):
            failure = ToolTimeoutError("MCP HTTP connection timed out")
        else:
            failure = McpConnectionError("MCP HTTP connection failed")
    except (TimeoutError, httpx2.TimeoutException):
        failure = ToolTimeoutError("MCP HTTP connection timed out")
    except (MCPError, httpx2.HTTPError, OSError):
        failure = McpConnectionError("MCP HTTP connection failed")
    except Exception:  # noqa: BLE001 - sanitize unknown MCP SDK transport errors
        failure = McpConnectionError("MCP HTTP connection failed")
    if failure is not None:
        raise failure


@asynccontextmanager
async def connect_mcp_client(
    config: AnyMcpServerConfig,
) -> AsyncGenerator[McpClient]:
    if isinstance(config, McpServerConfig):
        async with connect_stdio_client(config) as client:
            yield client
        return

    if isinstance(config, StreamableHttpMcpServerConfig):
        async with connect_streamable_http_client(config) as client:
            yield client
        return

    raise TypeError(f"Unsupported MCP config: {type(config).__name__}")


def make_public_tool_name(
    server_id: str,
    remote_name: str,
) -> str:
    normalized = re.sub(
        r"[^a-z0-9_]+",
        "_",
        f"mcp_{server_id}_{remote_name}".lower(),
    ).strip("_")

    if not normalized:
        raise McpInvalidToolDefinitionError(
            f"Cannot derive public tool name for {server_id}/{remote_name}"
        )

    return normalized[:64].rstrip("_")


def build_server_tools(
    *,
    config: McpServerPolicy,
    descriptors: Sequence[McpToolDescriptor],
    client: McpClient,
) -> tuple[Tool, ...]:
    unknown_parallel_tools = config.parallel_safe_tools - config.allowed_tools
    if unknown_parallel_tools:
        unknown_tools = ", ".join(sorted(unknown_parallel_tools))
        raise McpInvalidToolDefinitionError(
            f"MCP server {config.server_id} marks non-allowed tools "
            f"as parallel-safe: {unknown_tools}"
        )

    unknown_text_json_tools = config.text_json_tools - config.allowed_tools
    if unknown_text_json_tools:
        unknown_tools = ", ".join(sorted(unknown_text_json_tools))
        raise McpInvalidToolDefinitionError(
            f"MCP server {config.server_id} marks non-allowed tools as text JSON: {unknown_tools}"
        )

    remote_names = [descriptor.remote_name for descriptor in descriptors]
    if len(remote_names) != len(set(remote_names)):
        raise McpInvalidToolDefinitionError(
            f"MCP server {config.server_id} returned duplicate tool names"
        )
    discovered = set(remote_names)
    missing = config.allowed_tools - discovered
    if missing:
        missing_tools = ", ".join(sorted(missing))
        raise McpInvalidToolDefinitionError(
            f"MCP server {config.server_id} is missing allowed tools: {missing_tools}"
        )

    return tuple(
        McpToolAdapter(
            server_id=config.server_id,
            public_name=make_public_tool_name(
                config.server_id,
                descriptor.remote_name,
            ),
            descriptor=descriptor,
            client=client,
            parallel_safe=descriptor.remote_name in config.parallel_safe_tools,
            result_mode=(
                "text_json" if descriptor.remote_name in config.text_json_tools else "structured"
            ),
        )
        for descriptor in descriptors
        if descriptor.remote_name in config.allowed_tools
    )


class McpToolManager:
    def __init__(
        self,
        configs: Sequence[AnyMcpServerConfig],
        *,
        max_total_tools: int = 20,
        client_factory: McpClientFactory = connect_mcp_client,
    ) -> None:
        if max_total_tools < 1:
            raise ValueError("max_total_tools must be at least 1")

        self._configs = tuple(configs)
        self._client_factory = client_factory
        self._max_total_tools = max_total_tools
        self._exit_stack: AsyncExitStack | None = None
        self._tools: tuple[Tool, ...] | None = None

    async def start(self) -> tuple[Tool, ...]:
        if self._tools is not None:
            return self._tools

        exit_stack = AsyncExitStack()
        tools: list[Tool] = []
        public_names: set[str] = set()

        try:
            for config in self._configs:
                if len(tools) >= self._max_total_tools:
                    raise McpToolCatalogLimitError(
                        f"MCP tool catalog exceeds {self._max_total_tools} tools"
                    )
                client = await exit_stack.enter_async_context(self._client_factory(config))
                descriptors = await client.list_tools()
                server_tools = build_server_tools(
                    config=config,
                    descriptors=descriptors,
                    client=client,
                )
                for tool in server_tools:
                    if len(tools) >= self._max_total_tools:
                        raise McpToolCatalogLimitError(
                            f"MCP tool catalog exceeds {self._max_total_tools} tools"
                        )

                    name = tool.definition.name
                    if name in public_names:
                        raise McpInvalidToolDefinitionError(
                            f"Duplicate public MCP tool name: {name}"
                        )
                    public_names.add(name)
                    tools.append(tool)
        except BaseException:
            await exit_stack.aclose()
            raise
        self._exit_stack = exit_stack
        self._tools = tuple(tools)
        return self._tools

    async def aclose(self) -> None:
        exit_stack = self._exit_stack
        self._exit_stack = None
        self._tools = None

        if exit_stack is not None:
            await exit_stack.aclose()

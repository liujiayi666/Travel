import re
from collections.abc import AsyncGenerator, Callable, Sequence
from contextlib import AbstractAsyncContextManager, AsyncExitStack, asynccontextmanager
from dataclasses import dataclass

from mcp import Client as SdkClient
from mcp import StdioServerParameters

from app.agent.tools.base import Tool
from app.agent.tools.errors import McpInvalidToolDefinitionError
from app.agent.tools.mcp.adapter import McpToolAdapter
from app.agent.tools.mcp.client import McpClient, McpToolDescriptor, SdkMcpClient


@dataclass(frozen=True)
class McpServerConfig:
    server_id: str
    command: str
    args: tuple[str, ...]
    allowed_tools: frozenset[str]
    timeout: float
    max_tool_pages: int = 10
    max_tools: int = 10
    parallel_safe_tools: frozenset[str] = frozenset()


type McpClientFactory = Callable[
    [McpServerConfig],
    AbstractAsyncContextManager[McpClient],
]


@asynccontextmanager
async def connect_stdio_client(
    config: McpServerConfig,
) -> AsyncGenerator[McpClient]:
    parameters = StdioServerParameters(command=config.command, args=list(config.args))

    async with SdkClient(
        parameters,
        read_timeout_seconds=config.timeout,
    ) as sdk_client:
        yield SdkMcpClient(
            sdk_client,
            timeout=config.timeout,
            max_tool_pages=config.max_tool_pages,
            max_tools=config.max_tools,
        )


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
    config: McpServerConfig,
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
        )
        for descriptor in descriptors
        if descriptor.remote_name in config.allowed_tools
    )


class McpToolManager:
    def __init__(
        self,
        configs: Sequence[McpServerConfig],
        *,
        client_factory: McpClientFactory = connect_stdio_client,
    ) -> None:

        self._configs = tuple(configs)
        self._client_factory = client_factory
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
                client = await exit_stack.enter_async_context(self._client_factory(config))
                descriptors = await client.list_tools()
                server_tools = build_server_tools(
                    config=config,
                    descriptors=descriptors,
                    client=client,
                )
                for tool in server_tools:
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

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Protocol

from anyio import BrokenResourceError, ClosedResourceError
from mcp import Client as SdkClient
from mcp import MCPError

from app.agent.tools.errors import (
    McpCallError,
    McpConnectionError,
    McpToolCatalogLimitError,
    ToolTimeoutError,
)


@dataclass(frozen=True)
class McpToolDescriptor:
    remote_name: str
    description: str | None
    input_schema: dict[str, Any]


@dataclass(frozen=True)
class McpCallResult:
    content: Any
    structured_content: Any
    is_error: bool
    text_content: tuple[str, ...] = ()


def _extract_text_content(
    content: Sequence[Any],
) -> tuple[str, ...]:
    texts: list[str] = []

    for part in content:
        if getattr(part, "type", None) != "text":
            continue

        text = getattr(part, "text", None)
        if isinstance(text, str):
            texts.append(text)

    return tuple(texts)


class McpClient(Protocol):
    async def list_tools(self) -> tuple[McpToolDescriptor, ...]: ...
    async def call_tool(
        self,
        remote_name: str,
        arguments: dict[str, Any],
    ) -> McpCallResult: ...


class SdkMcpClient(McpClient):
    def __init__(
        self,
        client: SdkClient,
        *,
        timeout: float,
        max_tool_pages: int = 10,
        max_tools: int = 10,
    ) -> None:

        if timeout <= 0:
            raise ValueError("MCP timeout must be positive")
        if max_tool_pages < 1:
            raise ValueError("max_tool_pages must be at least 1")
        if max_tools < 1:
            raise ValueError("max_tools must be at least 1")

        self._max_tools = max_tools
        self._client = client
        self._timeout = timeout
        self._max_tool_pages = max_tool_pages

    async def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        descriptors: list[McpToolDescriptor] = []
        cursor: str | None = None

        try:
            async with asyncio.timeout(self._timeout):
                for _ in range(self._max_tool_pages):
                    page = await self._client.list_tools(cursor=cursor)
                    descriptors.extend(
                        McpToolDescriptor(
                            remote_name=tool.name,
                            description=tool.description,
                            input_schema=tool.input_schema,
                        )
                        for tool in page.tools
                    )
                    cursor = page.next_cursor
                    if len(descriptors) > self._max_tools:
                        raise McpToolCatalogLimitError(
                            f"MCP tool catalog exceeds {self._max_tools} tools"
                        )

                    if cursor is None:
                        return tuple(descriptors)
        except McpToolCatalogLimitError:
            raise
        except TimeoutError as exc:
            raise ToolTimeoutError("MCP tool discovery timed out") from exc
        except MCPError as exc:
            raise McpConnectionError("MCP tool discovery failed") from exc
        except Exception as exc:
            raise McpConnectionError("MCP connection failed during tool discovery") from exc

        raise McpConnectionError(f"MCP tool listing exceeded {self._max_tool_pages} pages")

    async def call_tool(
        self,
        remote_name: str,
        arguments: dict[str, Any],
    ) -> McpCallResult:
        try:
            async with asyncio.timeout(self._timeout):
                result = await self._client.call_tool(remote_name, arguments)

        except TimeoutError as exc:
            raise ToolTimeoutError("MCP tool call timed out") from exc
        except MCPError as exc:
            raise McpCallError("MCP tool call failed") from exc
        except (OSError, BrokenResourceError, ClosedResourceError) as exc:
            raise McpConnectionError("MCP connection failed during tool call") from exc
        except Exception as exc:
            raise McpCallError("MCP tool call failed") from exc
        return McpCallResult(
            content=result.content,
            structured_content=result.structured_content,
            is_error=result.is_error,
            text_content=_extract_text_content(result.content),
        )

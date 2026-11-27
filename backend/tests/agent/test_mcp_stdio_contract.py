import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


def make_server_parameters() -> StdioServerParameters:
    server_path = (
        Path(__file__).resolve().parents[2] / "mcp_servers" / "travel_places" / "server.py"
    )
    return StdioServerParameters(
        command=sys.executable,
        args=[str(server_path)],
    )


@pytest.mark.anyio
async def test_stdio_client_discovers_and_calls_search_places() -> None:
    async with (
        stdio_client(make_server_parameters()) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()

        listed = await session.list_tools()
        tool = next(item for item in listed.tools if item.name == "search_places")

        assert tool.description
        assert tool.input_schema["type"] == "object"
        assert tool.output_schema is not None

        result = await session.call_tool(
            "search_places",
            {
                "destination": "杭州",
                "interests": ["museum"],
            },
        )

        assert result.is_error is False
        assert result.structured_content is not None
        assert result.structured_content["destination"] == "杭州"
        assert result.structured_content["interests"] == ["museum"]
        assert [place["name"] for place in result.structured_content["places"]] == [
            "浙江省博物馆",
            "中国丝绸博物馆",
        ]


@pytest.mark.anyio
async def test_stdio_server_reports_invalid_tool_arguments() -> None:
    async with (
        stdio_client(make_server_parameters()) as (read_stream, write_stream),
        ClientSession(read_stream, write_stream) as session,
    ):
        await session.initialize()

        result = await session.call_tool("search_places", {})

        assert result.is_error is True
        assert result.structured_content is None

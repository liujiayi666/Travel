import uuid
from datetime import UTC, datetime
from typing import Any, Literal

import pytest

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall
from app.agent.tools.errors import (
    McpInvalidResultError,
    McpInvalidToolDefinitionError,
    ToolExecutionError,
    ToolInvalidArgumentsError,
)
from app.agent.tools.mcp.adapter import McpToolAdapter
from app.agent.tools.mcp.client import McpCallResult, McpToolDescriptor

TEST_CONTEXT = AgentRuntimeContext(
    user_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
    conversation_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
    current_time=datetime(2026, 11, 30, 6, 0, tzinfo=UTC),
    timezone="Asia/Shanghai",
)

SEARCH_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "destination": {"type": "string", "minLength": 1},
        "interests": {
            "type": "array",
            "items": {"type": "string"},
        },
    },
    "required": ["destination"],
    "additionalProperties": False,
}


class FakeMcpClient:
    def __init__(self, result: McpCallResult) -> None:
        self.result = result
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        return ()

    async def call_tool(
        self,
        remote_name: str,
        arguments: dict[str, Any],
    ) -> McpCallResult:
        self.calls.append((remote_name, arguments))
        return self.result


def make_adapter(
    result: McpCallResult,
    *,
    result_mode: Literal["structured", "text_json"] = "structured",
) -> tuple[McpToolAdapter, FakeMcpClient]:
    client = FakeMcpClient(result)
    adapter = McpToolAdapter(
        server_id="travel_places",
        public_name="mcp_travel_places_search_places",
        descriptor=McpToolDescriptor(
            remote_name="search_places",
            description="Search travel places",
            input_schema=SEARCH_SCHEMA,
        ),
        client=client,
        parallel_safe=True,
        result_mode=result_mode,
    )
    return adapter, client


def make_call(arguments: dict[str, Any]) -> ToolCall:
    return ToolCall(
        id="call_places_1",
        name="mcp_travel_places_search_places",
        arguments=arguments,
    )


@pytest.mark.anyio
async def test_adapter_maps_public_name_to_remote_name_and_success_result() -> None:
    adapter, client = make_adapter(
        McpCallResult(
            content=[],
            structured_content={
                "destination": "杭州",
                "places": [{"name": "浙江省博物馆"}],
            },
            is_error=False,
        )
    )

    result = await adapter.execute(
        make_call({"destination": "杭州"}),
        TEST_CONTEXT,
    )

    assert adapter.definition.name == "mcp_travel_places_search_places"
    assert client.calls == [("search_places", {"destination": "杭州"})]
    assert result.name == "mcp_travel_places_search_places"
    assert result.status == "success"
    assert result.data == {
        "destination": "杭州",
        "places": [{"name": "浙江省博物馆"}],
    }
    assert result.source == "mcp:travel_places"
    assert result.observed_at is not None


@pytest.mark.anyio
async def test_adapter_rejects_invalid_arguments_before_mcp_call() -> None:
    adapter, client = make_adapter(McpCallResult(content=[], structured_content={}, is_error=False))

    with pytest.raises(ToolInvalidArgumentsError):
        await adapter.execute(
            make_call({"interests": ["museum"]}),
            TEST_CONTEXT,
        )

    assert client.calls == []


@pytest.mark.anyio
async def test_adapter_returns_recoverable_error_from_mcp_result() -> None:
    adapter, _ = make_adapter(McpCallResult(content=[], structured_content=None, is_error=True))

    result = await adapter.execute(
        make_call({"destination": "杭州"}),
        TEST_CONTEXT,
    )

    assert result.status == "error"
    assert result.error_code == "mcp_tool_error"


@pytest.mark.anyio
async def test_adapter_rejects_missing_structured_content() -> None:
    adapter, _ = make_adapter(McpCallResult(content=[], structured_content=None, is_error=False))

    with pytest.raises(McpInvalidResultError):
        await adapter.execute(
            make_call({"destination": "杭州"}),
            TEST_CONTEXT,
        )


@pytest.mark.anyio
async def test_adapter_parses_configured_text_json_result() -> None:
    adapter, _ = make_adapter(
        McpCallResult(
            content=[],
            structured_content=None,
            is_error=False,
            text_content=('{"return": [{"location": "116.411220,39.915458"}]}',),
        ),
        result_mode="text_json",
    )

    result = await adapter.execute(
        make_call({"destination": "杭州"}),
        TEST_CONTEXT,
    )

    assert result.status == "success"
    assert result.data == {
        "return": [{"location": "116.411220,39.915458"}],
    }


@pytest.mark.anyio
async def test_adapter_rejects_invalid_json_text_result() -> None:
    adapter, _ = make_adapter(
        McpCallResult(
            content=[],
            structured_content=None,
            is_error=False,
            text_content=("{not-json",),
        ),
        result_mode="text_json",
    )

    with pytest.raises(McpInvalidResultError, match="invalid JSON text"):
        await adapter.execute(
            make_call({"destination": "杭州"}),
            TEST_CONTEXT,
        )


@pytest.mark.anyio
async def test_adapter_rejects_a_different_application_tool_name() -> None:
    adapter, client = make_adapter(McpCallResult(content=[], structured_content={}, is_error=False))
    call = ToolCall(
        id="call_wrong_tool",
        name="get_weather",
        arguments={"destination": "杭州"},
    )

    with pytest.raises(ToolExecutionError):
        await adapter.execute(call, TEST_CONTEXT)

    assert client.calls == []


def test_adapter_rejects_non_object_input_schema() -> None:
    with pytest.raises(McpInvalidToolDefinitionError):
        McpToolAdapter(
            server_id="travel_places",
            public_name="mcp_travel_places_search_places",
            descriptor=McpToolDescriptor(
                remote_name="search_places",
                description="Search travel places",
                input_schema={"type": "array"},
            ),
            client=FakeMcpClient(McpCallResult(content=[], structured_content={}, is_error=False)),
            parallel_safe=True,
        )


def test_adapter_rejects_malformed_object_input_schema() -> None:
    with pytest.raises(McpInvalidToolDefinitionError):
        McpToolAdapter(
            server_id="travel_places",
            public_name="mcp_travel_places_search_places",
            descriptor=McpToolDescriptor(
                remote_name="search_places",
                description="Search travel places",
                input_schema={
                    "type": "object",
                    "properties": "not-an-object",
                },
            ),
            client=FakeMcpClient(McpCallResult(content=[], structured_content={}, is_error=False)),
            parallel_safe=True,
        )

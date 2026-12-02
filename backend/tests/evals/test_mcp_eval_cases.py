from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

import pytest
from pydantic import SecretStr

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall
from app.agent.events import AgentStreamEvent, AgentStreamSink
from app.agent.orchestrator import run_agent
from app.agent.tools.errors import McpConnectionError
from app.agent.tools.mcp.client import (
    McpCallResult,
    McpToolDescriptor,
)
from app.agent.tools.mcp.manager import (
    AnyMcpServerConfig,
    McpClientFactory,
    McpToolManager,
    StreamableHttpMcpServerConfig,
)
from app.agent.tools.registry import ToolRegistry
from app.agent.trace import AgentRunTrace
from app.llm.contracts import (
    LlmAssistantMessage,
    LlmMessage,
    LlmRequest,
    LlmResponse,
    LlmToolResultMessage,
    LlmUsage,
)
from tests.evals.dataset import EvalCaseId
from tests.evals.harness import (
    FIXED_PRICING,
    FIXED_TIME,
    ScriptedProvider,
)
from tests.evals.report import record_eval_metrics

TEST_CONTEXT = AgentRuntimeContext(
    user_id=UUID("11111111-1111-1111-1111-111111111111"),
    conversation_id=UUID("22222222-2222-2222-2222-222222222222"),
    current_time=FIXED_TIME,
    timezone="Asia/Shanghai",
)

GEO_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "address": {"type": "string", "minLength": 1},
    },
    "required": ["address"],
    "additionalProperties": False,
}


class RecordingMcpClient:
    def __init__(
        self,
        *,
        server_id: str,
        structured_content: dict[str, object] | None = None,
        is_error: bool = False,
        call_error: Exception | None = None,
    ) -> None:
        self.server_id = server_id
        self.structured_content = structured_content
        self.is_error = is_error
        self.call_error = call_error
        self.closed = False
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def list_tools(self) -> tuple[McpToolDescriptor, ...]:
        return (
            McpToolDescriptor(
                remote_name="maps_geo",
                description="Convert an address to coordinates.",
                input_schema=GEO_SCHEMA,
            ),
        )

    async def call_tool(
        self,
        remote_name: str,
        arguments: dict[str, Any],
    ) -> McpCallResult:
        self.calls.append((remote_name, arguments))

        if self.call_error is not None:
            raise self.call_error

        return McpCallResult(
            content=[],
            structured_content=self.structured_content,
            is_error=self.is_error,
        )


def make_http_config(
    server_id: str,
    *,
    token: str,
) -> StreamableHttpMcpServerConfig:
    return StreamableHttpMcpServerConfig(
        server_id=server_id,
        url=f"https://{server_id}.example/mcp",
        allowed_tools=frozenset({"maps_geo"}),
        parallel_safe_tools=frozenset(),
        timeout=1,
        headers=(
            (
                "Authorization",
                SecretStr(f"Bearer {token}"),
            ),
        ),
    )


def make_factory(
    clients: dict[str, RecordingMcpClient],
    *,
    failures: dict[str, Exception] | None = None,
) -> tuple[McpClientFactory, list[AnyMcpServerConfig]]:
    seen_configs: list[AnyMcpServerConfig] = []

    @asynccontextmanager
    async def factory(
        config: AnyMcpServerConfig,
    ) -> AsyncGenerator[RecordingMcpClient]:
        seen_configs.append(config)

        failure = (failures or {}).get(config.server_id)
        if failure is not None:
            raise failure

        client = clients[config.server_id]
        try:
            yield client
        finally:
            client.closed = True

    return factory, seen_configs


def make_request(question: str) -> LlmRequest:
    return LlmRequest(
        messages=(
            LlmMessage(
                role="user",
                content=question,
            ),
        )
    )


def make_event_sink() -> tuple[list[AgentStreamEvent], AgentStreamSink]:
    events: list[AgentStreamEvent] = []

    async def collect(event: AgentStreamEvent) -> None:
        events.append(event)

    return events, collect


def tool_call(
    *,
    call_id: str,
    tool_name: str,
    address: str,
) -> ToolCall:
    return ToolCall(
        id=call_id,
        name=tool_name,
        arguments={"address": address},
    )


def record_case_metrics(
    case_id: str,
    *,
    input_tokens: int,
    output_tokens: int,
    provider_calls: int,
    tool_calls: int,
) -> None:
    usage = LlmUsage(
        input_tokens=input_tokens,
        output_tokens=output_tokens,
    )
    record_eval_metrics(
        case_id,
        tokens=usage.total_tokens,
        estimated_cost_usd=FIXED_PRICING.estimate_cost(usage),
        provider_calls=provider_calls,
        tool_calls=tool_calls,
    )


@pytest.mark.anyio
async def test_agent_routes_same_remote_tool_across_two_servers_without_token_leak() -> None:
    primary_token = "primary-secret-token"
    secondary_token = "secondary-secret-token"

    primary_client = RecordingMcpClient(
        server_id="amap_primary",
        structured_content={"server": "primary", "location": "116.4,39.9"},
    )
    secondary_client = RecordingMcpClient(
        server_id="amap_secondary",
        structured_content={"server": "secondary", "location": "121.4,31.2"},
    )
    factory, seen_configs = make_factory(
        {
            "amap_primary": primary_client,
            "amap_secondary": secondary_client,
        }
    )
    manager = McpToolManager(
        [
            make_http_config("amap_primary", token=primary_token),
            make_http_config("amap_secondary", token=secondary_token),
        ],
        max_total_tools=2,
        client_factory=factory,
    )
    primary_call = tool_call(
        call_id="call_primary_geo",
        tool_name="mcp_amap_primary_maps_geo",
        address="王府井",
    )
    secondary_call = tool_call(
        call_id="call_secondary_geo",
        tool_name="mcp_amap_secondary_maps_geo",
        address="天安门",
    )
    provider = ScriptedProvider(
        (
            LlmResponse(
                tool_calls=(
                    primary_call,
                    secondary_call,
                ),
                usage=LlmUsage(
                    input_tokens=12,
                    output_tokens=4,
                ),
            ),
            LlmResponse(
                message=LlmAssistantMessage(
                    content="两个地点都已成功定位。",
                ),
                usage=LlmUsage(
                    input_tokens=8,
                    output_tokens=3,
                ),
            ),
        )
    )
    trace = AgentRunTrace()
    events, event_sink = make_event_sink()

    try:
        tools = await manager.start()
        result = await run_agent(
            provider,
            ToolRegistry(tools),
            make_request("查询王府井和天安门的坐标。"),
            TEST_CONTEXT,
            max_steps=2,
            max_total_tokens=1_000,
            pricing=FIXED_PRICING,
            trace=trace,
            max_tool_calls_per_step=2,
            event_sink=event_sink,
        )
    finally:
        await manager.aclose()

    record_case_metrics(
        EvalCaseId.AGENT_ROUTES_TWO_MCP_SERVERS.value,
        input_tokens=20,
        output_tokens=7,
        provider_calls=2,
        tool_calls=2,
    )

    assert result.message.content == "两个地点都已成功定位。"
    assert primary_client.calls == [
        ("maps_geo", {"address": "王府井"}),
    ]
    assert secondary_client.calls == [
        ("maps_geo", {"address": "天安门"}),
    ]
    assert [
        (
            item.call_id,
            item.tool_name,
            item.status,
            item.error_code,
        )
        for item in trace.tool_calls
    ] == [
        (
            primary_call.id,
            primary_call.name,
            "success",
            None,
        ),
        (
            secondary_call.id,
            secondary_call.name,
            "success",
            None,
        ),
    ]

    tool_results = [
        message.tool_result
        for message in provider.requests[1].messages
        if isinstance(message, LlmToolResultMessage)
    ]
    assert [result.source for result in tool_results] == [
        "mcp:amap_primary",
        "mcp:amap_secondary",
    ]
    assert [type(event).__name__ for event in events] == [
        "ToolStartedEvent",
        "ToolCompletedEvent",
        "ToolStartedEvent",
        "ToolCompletedEvent",
    ]

    headers = [
        config.headers[0][1].get_secret_value()
        for config in seen_configs
        if isinstance(config, StreamableHttpMcpServerConfig)
    ]
    assert headers == [
        f"Bearer {primary_token}",
        f"Bearer {secondary_token}",
    ]

    serialized_outputs = " ".join(result.model_dump_json() for result in tool_results)
    assert primary_token not in serialized_outputs
    assert secondary_token not in serialized_outputs
    assert primary_token not in repr(trace)
    assert secondary_token not in repr(trace)
    assert primary_token not in repr(seen_configs)
    assert secondary_token not in repr(seen_configs)
    assert primary_client.closed is True
    assert secondary_client.closed is True


@pytest.mark.anyio
async def test_agent_recovers_from_mcp_domain_error() -> None:
    client = RecordingMcpClient(
        server_id="amap",
        is_error=True,
    )
    factory, _ = make_factory({"amap": client})
    manager = McpToolManager(
        [make_http_config("amap", token="amap-secret")],
        client_factory=factory,
    )
    geo_call = tool_call(
        call_id="call_geo_error",
        tool_name="mcp_amap_maps_geo",
        address="不存在的地点",
    )
    provider = ScriptedProvider(
        (
            LlmResponse(
                tool_calls=(geo_call,),
                usage=LlmUsage(
                    input_tokens=10,
                    output_tokens=2,
                ),
            ),
            LlmResponse(
                message=LlmAssistantMessage(
                    content="无法确认该地点的位置。",
                ),
                usage=LlmUsage(
                    input_tokens=8,
                    output_tokens=3,
                ),
            ),
        )
    )
    trace = AgentRunTrace()
    events, event_sink = make_event_sink()

    try:
        tools = await manager.start()
        result = await run_agent(
            provider,
            ToolRegistry(tools),
            make_request("查询不存在的地点。"),
            TEST_CONTEXT,
            max_steps=2,
            max_total_tokens=1_000,
            pricing=FIXED_PRICING,
            trace=trace,
            max_tool_calls_per_step=1,
            event_sink=event_sink,
        )
    finally:
        await manager.aclose()

    record_case_metrics(
        EvalCaseId.AGENT_RECOVERS_FROM_MCP_DOMAIN_ERROR.value,
        input_tokens=18,
        output_tokens=5,
        provider_calls=2,
        tool_calls=1,
    )

    assert result.message.content == "无法确认该地点的位置。"
    assert [
        (
            item.status,
            item.error_code,
        )
        for item in trace.tool_calls
    ] == [
        ("error", "mcp_tool_error"),
    ]
    assert [type(event).__name__ for event in events] == [
        "ToolStartedEvent",
        "ToolCompletedEvent",
    ]
    tool_results = [
        message.tool_result
        for message in provider.requests[1].messages
        if isinstance(message, LlmToolResultMessage)
    ]
    assert [
        (
            result.status,
            result.error_code,
        )
        for result in tool_results
    ] == [
        (
            "error",
            "mcp_tool_error",
        ),
    ]


@pytest.mark.anyio
async def test_agent_fails_closed_when_mcp_disconnects_during_call() -> None:
    client = RecordingMcpClient(
        server_id="amap",
        call_error=McpConnectionError("MCP connection closed"),
    )
    factory, _ = make_factory({"amap": client})
    manager = McpToolManager(
        [make_http_config("amap", token="amap-secret")],
        client_factory=factory,
    )
    geo_call = tool_call(
        call_id="call_geo_disconnected",
        tool_name="mcp_amap_maps_geo",
        address="王府井",
    )
    provider = ScriptedProvider(
        (
            LlmResponse(
                tool_calls=(geo_call,),
                usage=LlmUsage(
                    input_tokens=10,
                    output_tokens=2,
                ),
            ),
        )
    )
    trace = AgentRunTrace()
    events, event_sink = make_event_sink()

    try:
        tools = await manager.start()

        with pytest.raises(McpConnectionError) as exc_info:
            await run_agent(
                provider,
                ToolRegistry(tools),
                make_request("查询王府井。"),
                TEST_CONTEXT,
                max_steps=2,
                max_total_tokens=1_000,
                pricing=FIXED_PRICING,
                trace=trace,
                max_tool_calls_per_step=1,
                event_sink=event_sink,
            )
    finally:
        await manager.aclose()

    record_case_metrics(
        EvalCaseId.AGENT_FAILS_CLOSED_ON_MCP_DISCONNECT.value,
        input_tokens=10,
        output_tokens=2,
        provider_calls=1,
        tool_calls=1,
    )

    assert exc_info.value.code == "mcp_connection_failed"
    assert [
        (
            item.call_id,
            item.status,
            item.error_code,
        )
        for item in trace.tool_calls
    ] == [
        (
            geo_call.id,
            "failed",
            "mcp_connection_failed",
        ),
    ]
    assert [type(event).__name__ for event in events] == [
        "ToolStartedEvent",
        "ToolFailedEvent",
    ]
    assert len(provider.requests) == 1
    assert client.closed is True


@pytest.mark.anyio
async def test_later_mcp_server_failure_closes_previous_connection() -> None:
    primary_client = RecordingMcpClient(
        server_id="amap_primary",
        structured_content={"location": "116.4,39.9"},
    )
    factory, _ = make_factory(
        {
            "amap_primary": primary_client,
            "amap_secondary": RecordingMcpClient(
                server_id="amap_secondary",
            ),
        },
        failures={
            "amap_secondary": McpConnectionError(
                "secondary MCP failed to start",
            ),
        },
    )
    manager = McpToolManager(
        [
            make_http_config("amap_primary", token="primary-secret"),
            make_http_config("amap_secondary", token="secondary-secret"),
        ],
        client_factory=factory,
    )

    with pytest.raises(McpConnectionError):
        await manager.start()

    record_case_metrics(
        EvalCaseId.LATER_MCP_SERVER_FAILURE_CLOSES_PREVIOUS.value,
        input_tokens=0,
        output_tokens=0,
        provider_calls=0,
        tool_calls=0,
    )

    assert primary_client.closed is True
    assert primary_client.calls == []

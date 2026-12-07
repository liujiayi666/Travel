import asyncio
import uuid
from collections.abc import AsyncGenerator
from datetime import UTC, datetime
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall, ToolDefinition, ToolResult
from app.agent.errors import (
    AgentMaxStepsReachedError,
    AgentTokenBudgetExceededError,
    AgentToolCallLimitError,
)
from app.agent.events import (
    AgentStreamEvent,
    AgentStreamSink,
    ToolCompletedEvent,
    ToolFailedEvent,
    ToolStartedEvent,
)
from app.agent.orchestrator import run_agent as _run_agent
from app.agent.tools.errors import (
    ToolExecutionError,
    ToolInvalidArgumentsError,
    ToolNotAllowedError,
    ToolTimeoutError,
)
from app.agent.tools.registry import ToolRegistry
from app.agent.tools.travel.weather import WEATHER_DEFINITION
from app.agent.trace import AgentRunTrace
from app.core.config import settings
from app.llm.contracts import (
    LlmAssistantMessage,
    LlmMessage,
    LlmModelResponseCompleted,
    LlmPricing,
    LlmRequest,
    LlmResponse,
    LlmTextDelta,
    LlmToolCallsMessage,
    LlmToolResultMessage,
    LlmUsage,
)
from app.llm.errors import LlmOutputTruncatedError, LlmProviderError, LlmTimeoutError

DEFAULT_USAGE = LlmUsage(input_tokens=10, output_tokens=5)
TEST_CONTEXT = AgentRuntimeContext(
    user_id=uuid.UUID("11111111-1111-1111-1111-111111111111"),
    conversation_id=uuid.UUID("22222222-2222-2222-2222-222222222222"),
    current_time=datetime(2026, 11, 30, 14, 0, tzinfo=ZoneInfo("Asia/Shanghai")),
    timezone="Asia/Shanghai",
)


def make_event_sink() -> tuple[
    list[AgentStreamEvent],
    AgentStreamSink,
]:
    events: list[AgentStreamEvent] = []

    async def sink(event: AgentStreamEvent) -> None:
        events.append(event)

    return events, sink


async def run_agent(*args, **kwargs):
    kwargs.setdefault("max_tool_calls_per_step", 4)
    return await _run_agent(
        args[0],
        args[1],
        args[2],
        TEST_CONTEXT,
        *args[3:],
        **kwargs,
    )


class SequenceProvider:
    model = "test-model"

    def __init__(self, responses: list[LlmResponse]) -> None:
        self.responses = iter(responses)
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        return next(self.responses)

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmModelResponseCompleted, None]:
        self.requests.append(request)
        yield LlmModelResponseCompleted(
            response=next(self.responses),
        )


class RecordingWeatherTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    def __init__(self) -> None:
        self.calls: list[ToolCall] = []
        self.validations: list[ToolCall] = []
        self.contexts: list[AgentRuntimeContext] = []

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        self.validations.append(call)

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self.calls.append(call)
        self.contexts.append(context)
        return ToolResult(
            call_id=call.id,
            name=call.name,
            status="success",
            data={
                "location": {"name": "Hangzhou"},
                "temperature_max_c": 19.4,
            },
            source="fake-weather",
            observed_at=datetime.now(UTC),
        )


class DegradedWeatherTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    def __init__(self) -> None:
        self.calls: list[ToolCall] = []

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self.calls.append(call)
        return ToolResult(
            call_id=call.id,
            name=call.name,
            status="error",
            error_code="weather_location_not_found",
        )


class FailingWeatherTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        raise ToolExecutionError("private upstream failure")


class BlockingWeatherTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    def __init__(self) -> None:
        self.started = asyncio.Event()

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self.started.set()
        await asyncio.Event().wait()
        raise AssertionError("cancelled tool must not return")


class PreflightWeatherTool(RecordingWeatherTool):
    def __init__(self, *, invalid_call_id: str) -> None:
        super().__init__()
        self.invalid_call_id = invalid_call_id
        self.validation_attempts: list[ToolCall] = []

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        self.validation_attempts.append(call)
        if call.id == self.invalid_call_id:
            raise ToolInvalidArgumentsError("Weather tool arguments are invalid")


class CoordinatedParallelTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    def __init__(self) -> None:
        self.started_count = 0
        self.all_started = asyncio.Event()

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self.started_count += 1
        if self.started_count == 2:
            self.all_started.set()

        try:
            await asyncio.wait_for(self.all_started.wait(), timeout=0.5)
        except TimeoutError as exc:
            raise AssertionError("parallel-safe tools did not overlap") from exc

        delay = 0.03 if call.id == "call_parallel_1" else 0
        await asyncio.sleep(delay)
        return ToolResult(
            call_id=call.id,
            name=call.name,
            status="success",
            data={"call_id": call.id},
            source="parallel-test",
            observed_at=datetime.now(UTC),
        )


class CancellationProbeTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    def __init__(self) -> None:
        self.blocking_started = asyncio.Event()
        self.sibling_cancelled = asyncio.Event()

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        if call.id == "call_fail":
            await self.blocking_started.wait()
            raise ToolTimeoutError("parallel sibling failed")

        self.blocking_started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.sibling_cancelled.set()
            raise
        raise AssertionError("blocked tool must be cancelled")


class CallerCancellationRaceTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    def __init__(self) -> None:
        self.blocking_started = asyncio.Event()
        self.sibling_cancelled = asyncio.Event()
        self.run_task: asyncio.Task[object] | None = None

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        if call.id == "call_fail":
            await self.blocking_started.wait()
            if self.run_task is None:
                raise AssertionError("run task was not assigned")
            self.run_task.cancel()
            raise ToolTimeoutError("parallel sibling failed")

        self.blocking_started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.sibling_cancelled.set()
            raise
        raise AssertionError("blocked tool must be cancelled")


class BlockingParallelTool:
    definition = WEATHER_DEFINITION
    parallel_safe = True

    def __init__(self) -> None:
        self.started_count = 0
        self.cancelled_count = 0

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self.started_count += 1
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled_count += 1
            raise
        raise AssertionError("blocked parallel tool must be cancelled")


class MixedSafetyTool:
    def __init__(
        self,
        *,
        name: str,
        parallel_safe: bool,
        concurrency: dict[str, int],
    ) -> None:
        self.definition = ToolDefinition(
            name=name,
            description=f"Mixed safety test tool {name}",
            parameters={
                "type": "object",
                "properties": {},
                "additionalProperties": False,
            },
        )
        self.parallel_safe = parallel_safe
        self._concurrency = concurrency

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        pass

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self._concurrency["active"] += 1
        self._concurrency["max_active"] = max(
            self._concurrency["max_active"],
            self._concurrency["active"],
        )
        try:
            await asyncio.sleep(0.02)
            return ToolResult(
                call_id=call.id,
                name=call.name,
                status="success",
                data={"call_id": call.id},
                source="mixed-safety-test",
                observed_at=datetime.now(UTC),
            )
        finally:
            self._concurrency["active"] -= 1


class SlowProvider:
    model = "test-model"

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        await asyncio.sleep(0.05)
        return LlmResponse(
            message=LlmAssistantMessage(content="too late"),
            usage=DEFAULT_USAGE,
        )

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmModelResponseCompleted, None]:
        self.requests.append(request)
        await asyncio.sleep(0.05)
        yield LlmModelResponseCompleted(
            response=LlmResponse(
                message=LlmAssistantMessage(content="too late"),
                usage=DEFAULT_USAGE,
            )
        )


class TruncatedStreamProvider:
    model = "test-model"

    async def complete(self, request: LlmRequest) -> LlmResponse:
        raise AssertionError("truncated stream test must use stream")

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmTextDelta, None]:
        yield LlmTextDelta(text="partial")
        raise LlmOutputTruncatedError(
            "Language model output was truncated",
            usage=DEFAULT_USAGE,
        )


class BlockingProvider:
    model = "test-model"

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []
        self.started = asyncio.Event()

    async def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        self.started.set()
        await asyncio.Event().wait()
        raise AssertionError("cancelled provider must not return")

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmModelResponseCompleted, None]:
        self.requests.append(request)
        self.started.set()
        await asyncio.Event().wait()
        raise AssertionError("cancelled provider must not return")
        yield LlmModelResponseCompleted(
            response=LlmResponse(
                message=LlmAssistantMessage(content="unreachable"),
                usage=DEFAULT_USAGE,
            )
        )


def make_request() -> LlmRequest:
    return LlmRequest(
        items=[
            LlmMessage(role="user", content="杭州 11 月 20 日天气怎么样？"),
        ]
    )


def make_call(number: int) -> ToolCall:
    return ToolCall(
        id=f"call_weather_{number}",
        name="get_weather",
        arguments={
            "destination": "Hangzhou",
            "start_date": "2026-11-20",
            "end_date": "2026-11-20",
        },
    )


@pytest.mark.anyio
async def test_agent_loop_direct_answer_uses_one_provider_call() -> None:
    provider = SequenceProvider(
        [LlmResponse(message=LlmAssistantMessage(content="西湖"), usage=DEFAULT_USAGE)],
    )
    tool = RecordingWeatherTool()
    trace = AgentRunTrace()

    result = await run_agent(
        provider,
        ToolRegistry([tool]),
        make_request(),
        max_steps=3,
        max_total_tokens=1_000,
        trace=trace,
    )

    assert result.message.content == "西湖"
    assert result.steps == 1
    assert result.usage == DEFAULT_USAGE
    assert result.estimated_cost_usd is None
    assert len(provider.requests) == 1
    assert provider.requests[0].tools == (WEATHER_DEFINITION,)
    assert tool.calls == []
    assert trace.steps == 1
    assert trace.usage == DEFAULT_USAGE
    assert trace.model_responses[0].node == "agent_loop"
    assert trace.tool_calls == []


@pytest.mark.anyio
async def test_agent_loop_executes_two_tools_and_preserves_tool_history() -> None:
    first_call = make_call(1)
    second_call = make_call(2)
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call,),
                usage=LlmUsage(input_tokens=100, output_tokens=10),
            ),
            LlmResponse(
                tool_calls=(second_call,),
                usage=LlmUsage(input_tokens=120, output_tokens=8),
            ),
            LlmResponse(
                message=LlmAssistantMessage(content="杭州两天最高约 19°C。"),
                usage=LlmUsage(input_tokens=50, output_tokens=20),
            ),
        ]
    )
    tool = RecordingWeatherTool()
    trace = AgentRunTrace()

    result = await run_agent(
        provider,
        ToolRegistry([tool]),
        make_request(),
        max_steps=3,
        max_total_tokens=1_000,
        trace=trace,
    )

    assert result.message.content == "杭州两天最高约 19°C。"
    assert result.steps == 3
    assert result.usage == LlmUsage(input_tokens=270, output_tokens=38)
    assert len(provider.requests) == 3
    assert [len(request.items) for request in provider.requests] == [1, 3, 5]
    assert tool.calls == [first_call, second_call]
    assert tool.contexts == [TEST_CONTEXT, TEST_CONTEXT]

    for request in provider.requests:
        assert request.tools == (WEATHER_DEFINITION,)

    first_follow_up = provider.requests[1].items
    assert isinstance(first_follow_up[-2], LlmToolCallsMessage)
    assert isinstance(first_follow_up[-1], LlmToolResultMessage)
    assert first_follow_up[-2].tool_calls == (first_call,)
    assert first_follow_up[-1].tool_result.call_id == first_call.id

    second_follow_up = provider.requests[2].items
    assert isinstance(second_follow_up[-2], LlmToolCallsMessage)
    assert isinstance(second_follow_up[-1], LlmToolResultMessage)
    assert second_follow_up[-2].tool_calls == (second_call,)
    assert second_follow_up[-1].tool_result.call_id == second_call.id
    assert trace.steps == 3
    assert trace.usage == LlmUsage(input_tokens=270, output_tokens=38)
    assert [
        (
            tool_trace.sequence,
            tool_trace.call_id,
            tool_trace.tool_name,
            tool_trace.status,
            tool_trace.error_code,
        )
        for tool_trace in trace.tool_calls
    ] == [
        (1, first_call.id, "get_weather", "success", None),
        (2, second_call.id, "get_weather", "success", None),
    ]
    assert all(tool_trace.duration_ms >= 0 for tool_trace in trace.tool_calls)


@pytest.mark.anyio
async def test_agent_loop_executes_one_batch_of_tool_calls_in_order() -> None:
    first_call = make_call(1)
    second_call = make_call(2)
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call, second_call),
                usage=DEFAULT_USAGE,
            ),
            LlmResponse(
                message=LlmAssistantMessage(content="两个工具结果已汇总。"),
                usage=DEFAULT_USAGE,
            ),
        ]
    )
    tool = RecordingWeatherTool()
    trace = AgentRunTrace()

    result = await run_agent(
        provider,
        ToolRegistry([tool]),
        make_request(),
        max_steps=2,
        max_tool_calls_per_step=2,
        max_total_tokens=1_000,
        trace=trace,
    )

    assert result.message.content == "两个工具结果已汇总。"
    assert tool.validations == [first_call, second_call]
    assert tool.calls == [first_call, second_call]
    assert [len(request.items) for request in provider.requests] == [1, 4]

    follow_up = provider.requests[1].items
    assert isinstance(follow_up[-3], LlmToolCallsMessage)
    assert follow_up[-3].tool_calls == (first_call, second_call)
    first_result = follow_up[-2]
    second_result = follow_up[-1]
    assert isinstance(first_result, LlmToolResultMessage)
    assert isinstance(second_result, LlmToolResultMessage)
    assert [first_result.tool_result.call_id, second_result.tool_result.call_id] == [
        first_call.id,
        second_call.id,
    ]


@pytest.mark.anyio
async def test_agent_loop_emits_started_and_completed_for_successful_tool() -> None:
    call = make_call(1)
    provider = SequenceProvider(
        [
            LlmResponse(tool_calls=(call,), usage=DEFAULT_USAGE),
            LlmResponse(
                message=LlmAssistantMessage(content="工具执行完成。"),
                usage=DEFAULT_USAGE,
            ),
        ]
    )
    events, sink = make_event_sink()

    await run_agent(
        provider,
        ToolRegistry([RecordingWeatherTool()]),
        make_request(),
        max_steps=2,
        max_tool_calls_per_step=2,
        max_total_tokens=1_000,
        trace=AgentRunTrace(),
        event_sink=sink,
    )

    assert len(events) == 2
    started, completed = events
    assert started == ToolStartedEvent(
        step=1,
        call_id=call.id,
        tool_name=call.name,
    )
    assert isinstance(completed, ToolCompletedEvent)
    assert completed.step == 1
    assert completed.call_id == call.id
    assert completed.tool_name == call.name
    assert completed.status == "success"
    assert completed.error_code is None
    assert completed.duration_ms >= 0


@pytest.mark.anyio
async def test_agent_loop_emits_completed_for_domain_error() -> None:
    call = make_call(1)
    provider = SequenceProvider(
        [
            LlmResponse(tool_calls=(call,), usage=DEFAULT_USAGE),
            LlmResponse(
                message=LlmAssistantMessage(content="无法确认地点。"),
                usage=DEFAULT_USAGE,
            ),
        ]
    )
    events, sink = make_event_sink()

    await run_agent(
        provider,
        ToolRegistry([DegradedWeatherTool()]),
        make_request(),
        max_steps=2,
        max_tool_calls_per_step=2,
        max_total_tokens=1_000,
        trace=AgentRunTrace(),
        event_sink=sink,
    )

    assert isinstance(events[0], ToolStartedEvent)
    completed = events[1]
    assert isinstance(completed, ToolCompletedEvent)
    assert completed.step == 1
    assert completed.call_id == call.id
    assert completed.tool_name == call.name
    assert completed.status == "error"
    assert completed.error_code == "weather_location_not_found"
    assert completed.duration_ms >= 0


@pytest.mark.anyio
async def test_agent_loop_emits_failed_for_technical_tool_error() -> None:
    call = make_call(1)
    provider = SequenceProvider([LlmResponse(tool_calls=(call,), usage=DEFAULT_USAGE)])
    events, sink = make_event_sink()

    with pytest.raises(ToolExecutionError):
        await run_agent(
            provider,
            ToolRegistry([FailingWeatherTool()]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
            event_sink=sink,
        )

    assert isinstance(events[0], ToolStartedEvent)
    failed = events[1]
    assert isinstance(failed, ToolFailedEvent)
    assert failed.step == 1
    assert failed.call_id == call.id
    assert failed.tool_name == call.name
    assert failed.phase == "execution"
    assert failed.error_code == "tool_execution_error"
    assert failed.duration_ms >= 0


@pytest.mark.anyio
async def test_agent_loop_emits_validation_failure_without_started_event() -> None:
    call = make_call(1)
    provider = SequenceProvider([LlmResponse(tool_calls=(call,), usage=DEFAULT_USAGE)])
    events, sink = make_event_sink()

    with pytest.raises(ToolInvalidArgumentsError):
        await run_agent(
            provider,
            ToolRegistry([PreflightWeatherTool(invalid_call_id=call.id)]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
            event_sink=sink,
        )

    assert len(events) == 1
    failed = events[0]
    assert isinstance(failed, ToolFailedEvent)
    assert failed.step == 1
    assert failed.call_id == call.id
    assert failed.tool_name == call.name
    assert failed.phase == "validation"
    assert failed.error_code == "tool_invalid_arguments"
    assert failed.duration_ms >= 0


@pytest.mark.anyio
async def test_parallel_safe_batch_overlaps_and_preserves_result_order() -> None:
    first_call = ToolCall(
        id="call_parallel_1",
        name="get_weather",
        arguments={},
    )
    second_call = ToolCall(
        id="call_parallel_2",
        name="get_weather",
        arguments={},
    )
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call, second_call),
                usage=DEFAULT_USAGE,
            ),
            LlmResponse(
                message=LlmAssistantMessage(content="并行结果已汇总。"),
                usage=DEFAULT_USAGE,
            ),
        ]
    )
    tool = CoordinatedParallelTool()
    trace = AgentRunTrace()

    result = await run_agent(
        provider,
        ToolRegistry([tool]),
        make_request(),
        max_steps=2,
        max_tool_calls_per_step=2,
        max_total_tokens=1_000,
        trace=trace,
    )

    assert result.message.content == "并行结果已汇总。"
    follow_up = provider.requests[1].items
    assert isinstance(follow_up[-3], LlmToolCallsMessage)
    assert follow_up[-3].tool_calls == (first_call, second_call)
    first_result = follow_up[-2]
    second_result = follow_up[-1]
    assert isinstance(first_result, LlmToolResultMessage)
    assert isinstance(second_result, LlmToolResultMessage)
    assert [first_result.tool_result.call_id, second_result.tool_result.call_id] == [
        first_call.id,
        second_call.id,
    ]
    assert [item.call_id for item in trace.tool_calls] == [
        first_call.id,
        second_call.id,
    ]


@pytest.mark.anyio
async def test_parallel_tool_events_are_correlated_by_call_id() -> None:
    first_call = ToolCall(
        id="call_parallel_1",
        name="get_weather",
        arguments={},
    )
    second_call = ToolCall(
        id="call_parallel_2",
        name="get_weather",
        arguments={},
    )
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call, second_call),
                usage=DEFAULT_USAGE,
            ),
            LlmResponse(
                message=LlmAssistantMessage(content="并行结果已汇总。"),
                usage=DEFAULT_USAGE,
            ),
        ]
    )
    events, sink = make_event_sink()

    await run_agent(
        provider,
        ToolRegistry([CoordinatedParallelTool()]),
        make_request(),
        max_steps=2,
        max_tool_calls_per_step=2,
        max_total_tokens=1_000,
        trace=AgentRunTrace(),
        event_sink=sink,
    )

    started_events = [event for event in events if isinstance(event, ToolStartedEvent)]
    completed_events = [event for event in events if isinstance(event, ToolCompletedEvent)]
    assert {event.call_id for event in started_events} == {
        first_call.id,
        second_call.id,
    }
    assert {event.call_id for event in completed_events} == {
        first_call.id,
        second_call.id,
    }


@pytest.mark.anyio
async def test_parallel_unhandled_task_error_is_not_masked_as_cancellation() -> None:
    first_call = ToolCall(
        id="call_parallel_1",
        name="get_weather",
        arguments={},
    )
    second_call = ToolCall(
        id="call_parallel_2",
        name="get_weather",
        arguments={},
    )
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call, second_call),
                usage=DEFAULT_USAGE,
            )
        ]
    )

    async def failing_sink(event: AgentStreamEvent) -> None:
        if isinstance(event, ToolStartedEvent) and event.call_id == first_call.id:
            raise RuntimeError("event sink failed")

    with pytest.raises(RuntimeError, match="event sink failed"):
        await run_agent(
            provider,
            ToolRegistry([RecordingWeatherTool()]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
            event_sink=failing_sink,
        )


@pytest.mark.anyio
async def test_mixed_safety_batch_falls_back_to_serial_execution() -> None:
    concurrency = {"active": 0, "max_active": 0}
    safe_tool = MixedSafetyTool(
        name="safe_tool",
        parallel_safe=True,
        concurrency=concurrency,
    )
    unsafe_tool = MixedSafetyTool(
        name="unsafe_tool",
        parallel_safe=False,
        concurrency=concurrency,
    )
    calls = (
        ToolCall(id="call_safe", name="safe_tool", arguments={}),
        ToolCall(id="call_unsafe", name="unsafe_tool", arguments={}),
    )
    provider = SequenceProvider(
        [
            LlmResponse(tool_calls=calls, usage=DEFAULT_USAGE),
            LlmResponse(
                message=LlmAssistantMessage(content="混合批次完成。"),
                usage=DEFAULT_USAGE,
            ),
        ]
    )

    result = await run_agent(
        provider,
        ToolRegistry([safe_tool, unsafe_tool]),
        make_request(),
        max_steps=2,
        max_tool_calls_per_step=2,
        max_total_tokens=1_000,
        trace=AgentRunTrace(),
    )

    assert result.message.content == "混合批次完成。"
    assert concurrency["max_active"] == 1


@pytest.mark.anyio
async def test_parallel_technical_failure_cancels_sibling_and_orders_trace() -> None:
    blocking_call = ToolCall(
        id="call_blocking",
        name="get_weather",
        arguments={},
    )
    failing_call = ToolCall(
        id="call_fail",
        name="get_weather",
        arguments={},
    )
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(blocking_call, failing_call),
                usage=DEFAULT_USAGE,
            )
        ]
    )
    tool = CancellationProbeTool()
    trace = AgentRunTrace()

    with pytest.raises(ToolTimeoutError):
        await run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=trace,
        )

    assert tool.sibling_cancelled.is_set()
    assert [(item.call_id, item.status, item.error_code) for item in trace.tool_calls] == [
        (blocking_call.id, "failed", "cancelled"),
        (failing_call.id, "failed", "tool_timeout"),
    ]


@pytest.mark.anyio
async def test_caller_cancellation_wins_when_parallel_sibling_fails() -> None:
    blocking_call = ToolCall(
        id="call_blocking",
        name="get_weather",
        arguments={},
    )
    failing_call = ToolCall(
        id="call_fail",
        name="get_weather",
        arguments={},
    )
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(blocking_call, failing_call),
                usage=DEFAULT_USAGE,
            )
        ]
    )
    tool = CallerCancellationRaceTool()

    run_task = asyncio.create_task(
        run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
        )
    )
    tool.run_task = run_task

    with pytest.raises(asyncio.CancelledError):
        await run_task

    assert tool.sibling_cancelled.is_set()


@pytest.mark.anyio
async def test_agent_deadline_cancels_all_parallel_tools(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "agent_run_timeout", 0.01)
    calls = (
        ToolCall(id="call_block_1", name="get_weather", arguments={}),
        ToolCall(id="call_block_2", name="get_weather", arguments={}),
    )
    provider = SequenceProvider([LlmResponse(tool_calls=calls, usage=DEFAULT_USAGE)])
    tool = BlockingParallelTool()
    trace = AgentRunTrace()

    with pytest.raises(LlmTimeoutError, match="Agent run timed out"):
        await run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=trace,
        )

    assert tool.started_count == 2
    assert tool.cancelled_count == 2
    assert [(item.call_id, item.error_code) for item in trace.tool_calls] == [
        ("call_block_1", "cancelled"),
        ("call_block_2", "cancelled"),
    ]


@pytest.mark.anyio
async def test_agent_loop_preflights_every_tool_before_executing_any() -> None:
    first_call = make_call(1)
    invalid_call = make_call(2)
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call, invalid_call),
                usage=DEFAULT_USAGE,
            )
        ]
    )
    tool = PreflightWeatherTool(invalid_call_id=invalid_call.id)
    trace = AgentRunTrace()

    with pytest.raises(ToolInvalidArgumentsError):
        await run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=trace,
        )

    assert tool.validation_attempts == [first_call, invalid_call]
    assert tool.calls == []
    assert [(item.call_id, item.error_code) for item in trace.tool_calls] == [
        (invalid_call.id, "tool_invalid_arguments")
    ]


@pytest.mark.anyio
async def test_agent_loop_rejects_tool_batch_over_limit_before_validation() -> None:
    calls = (make_call(1), make_call(2), make_call(3))
    provider = SequenceProvider([LlmResponse(tool_calls=calls, usage=DEFAULT_USAGE)])
    tool = RecordingWeatherTool()

    with pytest.raises(AgentToolCallLimitError):
        await run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
        )

    assert tool.validations == []
    assert tool.calls == []


@pytest.mark.anyio
async def test_agent_loop_rejects_duplicate_call_ids_before_validation() -> None:
    first_call = make_call(1)
    duplicate_call = first_call.model_copy(update={"arguments": {}})
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call, duplicate_call),
                usage=DEFAULT_USAGE,
            )
        ]
    )
    tool = RecordingWeatherTool()

    with pytest.raises(LlmProviderError, match="duplicate tool call ids"):
        await run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=2,
            max_tool_calls_per_step=2,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
        )

    assert tool.validations == []
    assert tool.calls == []


@pytest.mark.anyio
async def test_agent_loop_passes_recoverable_tool_error_to_next_model_call() -> None:
    call = make_call(1)
    provider = SequenceProvider(
        [
            LlmResponse(tool_calls=(call,), usage=DEFAULT_USAGE),
            LlmResponse(
                message=LlmAssistantMessage(content="无法确认该地点天气。"),
                usage=DEFAULT_USAGE,
            ),
        ]
    )
    tool = DegradedWeatherTool()
    trace = AgentRunTrace()

    result = await run_agent(
        provider,
        ToolRegistry([tool]),
        make_request(),
        max_steps=3,
        max_total_tokens=1_000,
        trace=trace,
    )

    assert result.message.content == "无法确认该地点天气。"
    assert tool.calls == [call]
    assert len(provider.requests) == 2

    tool_result_message = provider.requests[1].items[-1]
    assert isinstance(tool_result_message, LlmToolResultMessage)
    assert tool_result_message.tool_result.status == "error"
    assert tool_result_message.tool_result.error_code == "weather_location_not_found"
    assert len(trace.tool_calls) == 1
    assert trace.tool_calls[0].status == "error"
    assert trace.tool_calls[0].error_code == "weather_location_not_found"


@pytest.mark.anyio
async def test_agent_loop_does_not_execute_tool_on_last_permitted_step() -> None:
    first_call = make_call(1)
    last_call = make_call(2)
    provider = SequenceProvider(
        [
            LlmResponse(tool_calls=(first_call,), usage=DEFAULT_USAGE),
            LlmResponse(tool_calls=(last_call,), usage=DEFAULT_USAGE),
        ]
    )
    tool = RecordingWeatherTool()
    trace = AgentRunTrace()

    with pytest.raises(AgentMaxStepsReachedError) as exc_info:
        await run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=2,
            max_total_tokens=1_000,
            trace=trace,
        )

    assert exc_info.value.max_steps == 2
    assert len(provider.requests) == 2
    assert tool.calls == [first_call]
    assert len(trace.tool_calls) == 1
    assert trace.tool_calls[0].call_id == first_call.id


@pytest.mark.anyio
async def test_agent_loop_rejects_unknown_tool_even_on_last_step() -> None:
    unknown_call = ToolCall(
        id="call_delete",
        name="delete_everything",
        arguments={},
    )
    provider = SequenceProvider([LlmResponse(tool_calls=(unknown_call,), usage=DEFAULT_USAGE)])

    with pytest.raises(ToolNotAllowedError):
        await run_agent(
            provider,
            ToolRegistry([]),
            make_request(),
            max_steps=1,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
        )

    assert len(provider.requests) == 1


@pytest.mark.anyio
async def test_agent_loop_rejects_non_positive_step_limit_before_calling_provider() -> None:
    provider = SequenceProvider([])

    with pytest.raises(ValueError, match="max_steps must be at least 1"):
        await run_agent(
            provider,
            ToolRegistry([]),
            make_request(),
            max_steps=0,
            max_total_tokens=1_000,
            trace=AgentRunTrace(),
        )

    assert provider.requests == []


@pytest.mark.anyio
async def test_agent_loop_rejects_non_positive_token_budget_before_calling_provider() -> None:
    provider = SequenceProvider([])

    with pytest.raises(ValueError, match="max_total_tokens must be at least 1"):
        await run_agent(
            provider,
            ToolRegistry([]),
            make_request(),
            max_steps=3,
            max_total_tokens=0,
            trace=AgentRunTrace(),
        )

    assert provider.requests == []


@pytest.mark.anyio
async def test_agent_loop_maps_total_deadline_to_llm_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "agent_run_timeout", 0.001)
    provider = SlowProvider()
    trace = AgentRunTrace()

    with pytest.raises(LlmTimeoutError, match="Agent run timed out"):
        await run_agent(
            provider,
            ToolRegistry([]),
            make_request(),
            max_steps=3,
            max_total_tokens=1_000,
            trace=trace,
        )

    assert len(provider.requests) == 1
    assert trace.steps == 0
    assert trace.tool_calls == []


@pytest.mark.anyio
async def test_agent_loop_records_usage_before_propagating_stream_truncation() -> None:
    trace = AgentRunTrace()
    events, event_sink = make_event_sink()

    with pytest.raises(LlmOutputTruncatedError):
        await run_agent(
            TruncatedStreamProvider(),
            ToolRegistry([]),
            make_request(),
            max_steps=3,
            max_total_tokens=1_000,
            trace=trace,
            event_sink=event_sink,
        )

    assert trace.steps == 1
    assert trace.usage == DEFAULT_USAGE
    assert [(event.step, event.node) for event in trace.model_responses] == [(1, "agent_loop")]
    assert [event.text for event in events if isinstance(event, LlmTextDelta)] == ["partial"]


@pytest.mark.anyio
async def test_agent_loop_propagates_cancellation_without_executing_tool() -> None:
    provider = BlockingProvider()
    tool = RecordingWeatherTool()
    trace = AgentRunTrace()
    task = asyncio.create_task(
        run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=3,
            max_total_tokens=1_000,
            trace=trace,
        )
    )

    await provider.started.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert len(provider.requests) == 1
    assert tool.calls == []
    assert trace.steps == 0
    assert trace.tool_calls == []


@pytest.mark.anyio
async def test_agent_loop_stops_before_tool_when_token_budget_is_exceeded() -> None:
    first_call = make_call(1)
    second_call = make_call(2)
    provider = SequenceProvider(
        [
            LlmResponse(
                tool_calls=(first_call,),
                usage=LlmUsage(input_tokens=60, output_tokens=10),
            ),
            LlmResponse(
                tool_calls=(second_call,),
                usage=LlmUsage(input_tokens=30, output_tokens=20),
            ),
        ]
    )
    tool = RecordingWeatherTool()
    trace = AgentRunTrace()

    with pytest.raises(AgentTokenBudgetExceededError) as exc_info:
        await run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=3,
            max_total_tokens=100,
            trace=trace,
        )

    error = exc_info.value
    assert error.max_total_tokens == 100
    assert error.input_tokens == 90
    assert error.output_tokens == 30
    assert error.steps == 2
    assert len(provider.requests) == 2
    assert tool.calls == [first_call]
    assert trace.usage == LlmUsage(input_tokens=90, output_tokens=30)
    assert len(trace.tool_calls) == 1
    assert trace.tool_calls[0].call_id == first_call.id


@pytest.mark.anyio
async def test_agent_loop_records_technical_tool_failure() -> None:
    call = make_call(1)
    provider = SequenceProvider([LlmResponse(tool_calls=(call,), usage=DEFAULT_USAGE)])
    trace = AgentRunTrace()

    with pytest.raises(ToolExecutionError):
        await run_agent(
            provider,
            ToolRegistry([FailingWeatherTool()]),
            make_request(),
            max_steps=3,
            max_total_tokens=1_000,
            trace=trace,
        )

    assert trace.steps == 1
    assert len(trace.tool_calls) == 1
    assert trace.tool_calls[0].call_id == call.id
    assert trace.tool_calls[0].status == "failed"
    assert trace.tool_calls[0].error_code == "tool_execution_error"


@pytest.mark.anyio
async def test_agent_loop_records_cancelled_tool() -> None:
    call = make_call(1)
    provider = SequenceProvider([LlmResponse(tool_calls=(call,), usage=DEFAULT_USAGE)])
    tool = BlockingWeatherTool()
    trace = AgentRunTrace()
    task = asyncio.create_task(
        run_agent(
            provider,
            ToolRegistry([tool]),
            make_request(),
            max_steps=3,
            max_total_tokens=1_000,
            trace=trace,
        )
    )

    await tool.started.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    assert len(trace.tool_calls) == 1
    assert trace.tool_calls[0].status == "failed"
    assert trace.tool_calls[0].error_code == "cancelled"


@pytest.mark.anyio
async def test_agent_loop_does_not_return_final_answer_that_exceeds_token_budget() -> None:
    provider = SequenceProvider(
        [
            LlmResponse(
                message=LlmAssistantMessage(content="too expensive"),
                usage=LlmUsage(input_tokens=80, output_tokens=30),
            )
        ]
    )
    trace = AgentRunTrace()

    with pytest.raises(AgentTokenBudgetExceededError):
        await run_agent(
            provider,
            ToolRegistry([]),
            make_request(),
            max_steps=3,
            max_total_tokens=100,
            trace=trace,
        )

    assert len(provider.requests) == 1
    assert trace.steps == 1
    assert trace.usage == LlmUsage(input_tokens=80, output_tokens=30)


@pytest.mark.anyio
async def test_agent_loop_returns_estimated_cost_from_cumulative_usage() -> None:
    provider = SequenceProvider(
        [
            LlmResponse(
                message=LlmAssistantMessage(content="西湖"),
                usage=LlmUsage(input_tokens=10, output_tokens=5),
            )
        ]
    )
    pricing = LlmPricing(
        input_usd_per_million=Decimal(1),
        output_usd_per_million=Decimal(2),
    )
    trace = AgentRunTrace()

    result = await run_agent(
        provider,
        ToolRegistry([]),
        make_request(),
        max_steps=3,
        max_total_tokens=1_000,
        pricing=pricing,
        trace=trace,
    )

    assert result.estimated_cost_usd == Decimal("0.00002")
    assert result.usage is trace.usage

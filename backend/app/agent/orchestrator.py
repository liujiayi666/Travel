import asyncio
import time
from contextlib import aclosing
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall, ToolResult
from app.agent.errors import (
    AgentMaxStepsReachedError,
    AgentTokenBudgetExceededError,
    AgentToolCallLimitError,
)
from app.agent.events import (
    AgentStreamSink,
    ToolCompletedEvent,
    ToolFailedEvent,
    ToolStartedEvent,
    publish_agent_stream_event,
)
from app.agent.tools.base import Tool
from app.agent.tools.errors import ToolError
from app.agent.tools.registry import ToolRegistry
from app.agent.trace import AgentRunTrace
from app.core.config import settings
from app.llm.contracts import (
    LlmAssistantMessage,
    LlmContextMessage,
    LlmModelResponseCompleted,
    LlmPricing,
    LlmProvider,
    LlmRequest,
    LlmResponse,
    LlmTextDelta,
    LlmToolCallsMessage,
    LlmToolResultMessage,
    LlmUsage,
)
from app.llm.errors import (
    LlmOutputTruncatedError,
    LlmProviderError,
    LlmTimeoutError,
)


@dataclass(frozen=True)
class AgentRunResult:
    message: LlmAssistantMessage
    steps: int
    usage: LlmUsage
    estimated_cost_usd: Decimal | None


type PreparedToolCall = tuple[ToolCall, Tool]


def _record_failed_tool(
    trace: AgentRunTrace,
    *,
    call: ToolCall,
    error_code: str,
    started_at: datetime,
    started_monotonic: float,
) -> None:
    trace.record_tool(
        call_id=call.id,
        tool_name=call.name,
        status="failed",
        error_code=error_code,
        started_at=started_at,
        started_monotonic=started_monotonic,
    )


async def _execute_serial_tools(
    prepared_calls: list[PreparedToolCall],
    *,
    step: int,
    context: AgentRuntimeContext,
    trace: AgentRunTrace,
    event_sink: AgentStreamSink | None,
) -> list[ToolResult]:
    tool_results: list[ToolResult] = []

    for call, tool in prepared_calls:
        started_at = datetime.now(UTC)
        started_monotonic = time.perf_counter()
        await publish_agent_stream_event(
            event_sink,
            ToolStartedEvent(
                step=step,
                call_id=call.id,
                tool_name=call.name,
            ),
        )

        try:
            tool_result = await tool.execute(call, context)
        except asyncio.CancelledError:
            duration_ms = _elapsed_ms(started_monotonic)
            await publish_agent_stream_event(
                event_sink,
                ToolFailedEvent(
                    step=step,
                    call_id=call.id,
                    tool_name=call.name,
                    phase="execution",
                    error_code="cancelled",
                    duration_ms=duration_ms,
                ),
            )
            _record_failed_tool(
                trace,
                call=call,
                error_code="cancelled",
                started_at=started_at,
                started_monotonic=started_monotonic,
            )

            raise
        except ToolError as exc:
            duration_ms = _elapsed_ms(started_monotonic)
            await publish_agent_stream_event(
                event_sink,
                ToolFailedEvent(
                    step=step,
                    call_id=call.id,
                    tool_name=call.name,
                    phase="execution",
                    error_code=exc.code,
                    duration_ms=duration_ms,
                ),
            )
            _record_failed_tool(
                trace,
                call=call,
                error_code=exc.code,
                started_at=started_at,
                started_monotonic=started_monotonic,
            )
            raise
        except Exception:
            duration_ms = _elapsed_ms(started_monotonic)
            await publish_agent_stream_event(
                event_sink,
                ToolFailedEvent(
                    step=step,
                    call_id=call.id,
                    tool_name=call.name,
                    phase="execution",
                    error_code="tool_execution_error",
                    duration_ms=duration_ms,
                ),
            )
            _record_failed_tool(
                trace,
                call=call,
                error_code="tool_execution_error",
                started_at=started_at,
                started_monotonic=started_monotonic,
            )
            raise
        else:
            duration_ms = _elapsed_ms(started_monotonic)
            await publish_agent_stream_event(
                event_sink,
                ToolCompletedEvent(
                    step=step,
                    call_id=call.id,
                    tool_name=call.name,
                    status=tool_result.status,
                    error_code=tool_result.error_code,
                    duration_ms=duration_ms,
                ),
            )
            trace.record_tool(
                call_id=call.id,
                tool_name=call.name,
                status=tool_result.status,
                error_code=tool_result.error_code,
                started_at=started_at,
                started_monotonic=started_monotonic,
            )
            tool_results.append(tool_result)

    return tool_results


async def _execute_parallel_tools(
    prepared_calls: list[PreparedToolCall],
    *,
    step: int,
    context: AgentRuntimeContext,
    trace: AgentRunTrace,
    event_sink: AgentStreamSink | None,
) -> list[ToolResult]:
    attempts = [
        (
            call,
            tool,
            datetime.now(UTC),
            time.perf_counter(),
        )
        for call, tool in prepared_calls
    ]
    results: dict[int, ToolResult] = {}
    failures: dict[int, BaseException] = {}
    caller_cancelled = False

    async def execute_one(
        index: int,
        call: ToolCall,
        tool: Tool,
        started_monotonic: float,
    ) -> None:
        await publish_agent_stream_event(
            event_sink,
            ToolStartedEvent(
                step=step,
                call_id=call.id,
                tool_name=call.name,
            ),
        )

        try:
            result = await tool.execute(call, context)
        except asyncio.CancelledError:
            await publish_agent_stream_event(
                event_sink,
                ToolFailedEvent(
                    step=step,
                    call_id=call.id,
                    tool_name=call.name,
                    phase="execution",
                    error_code="cancelled",
                    duration_ms=_elapsed_ms(started_monotonic),
                ),
            )
            raise
        except BaseException as exc:
            error_code = exc.code if isinstance(exc, ToolError) else "tool_execution_error"
            await publish_agent_stream_event(
                event_sink,
                ToolFailedEvent(
                    step=step,
                    call_id=call.id,
                    tool_name=call.name,
                    phase="execution",
                    error_code=error_code,
                    duration_ms=_elapsed_ms(started_monotonic),
                ),
            )
            failures[index] = exc
            raise
        else:
            await publish_agent_stream_event(
                event_sink,
                ToolCompletedEvent(
                    step=step,
                    call_id=call.id,
                    tool_name=call.name,
                    status=result.status,
                    error_code=result.error_code,
                    duration_ms=_elapsed_ms(started_monotonic),
                ),
            )
            results[index] = result

    tasks = [
        asyncio.create_task(
            execute_one(
                index,
                call,
                tool,
                started_monotonic,
            )
        )
        for index, (call, tool, _, started_monotonic) in enumerate(attempts)
    ]

    try:
        _, pending = await asyncio.wait(
            tasks,
            return_when=asyncio.FIRST_EXCEPTION,
        )
    except asyncio.CancelledError:
        caller_cancelled = True
    else:
        for task in pending:
            task.cancel()

    if caller_cancelled:
        for task in tasks:
            task.cancel()

    try:
        task_outcomes = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )
    except asyncio.CancelledError:
        caller_cancelled = True
        for task in tasks:
            task.cancel()
        task_outcomes = await asyncio.gather(
            *tasks,
            return_exceptions=True,
        )

    # execute_one normally records failures itself. This captures unexpected
    # programming errors outside its handled tool-execution section.
    for index, outcome in enumerate(task_outcomes):
        if (
            isinstance(outcome, BaseException)
            and not isinstance(outcome, asyncio.CancelledError)
            and index not in failures
        ):
            failures[index] = outcome

    # Trace order follows model ToolCall order, not completion order.
    for index, (call, _, started_at, started_monotonic) in enumerate(attempts):
        result = results.get(index)
        if result is not None:
            trace.record_tool(
                call_id=call.id,
                tool_name=call.name,
                status=result.status,
                error_code=result.error_code,
                started_at=started_at,
                started_monotonic=started_monotonic,
            )
            continue

        failure = failures.get(index)
        if failure is None:
            error_code = "cancelled"
        elif isinstance(failure, ToolError):
            error_code = failure.code
        else:
            error_code = "tool_execution_error"

        _record_failed_tool(
            trace,
            call=call,
            error_code=error_code,
            started_at=started_at,
            started_monotonic=started_monotonic,
        )

    if caller_cancelled:
        raise asyncio.CancelledError()

    if failures:
        raise failures[min(failures)]

    if len(results) != len(attempts):
        raise asyncio.CancelledError()

    return [results[index] for index in range(len(attempts))]


def _elapsed_ms(started_monotonic: float) -> int:
    return max(
        0,
        round((time.perf_counter() - started_monotonic) * 1000),
    )


async def run_agent(
    provider: LlmProvider,
    registry: ToolRegistry,
    request: LlmRequest,
    context: AgentRuntimeContext,
    *,
    max_steps: int,
    max_total_tokens: int,
    pricing: LlmPricing | None = None,
    trace: AgentRunTrace,
    max_tool_calls_per_step: int,
    event_sink: AgentStreamSink | None = None,
) -> AgentRunResult:
    if max_steps < 1:
        raise ValueError("max_steps must be at least 1")
    if max_total_tokens < 1:
        raise ValueError("max_total_tokens must be at least 1")

    if max_tool_calls_per_step < 1:
        raise ValueError("max_tool_calls_per_step must be at least 1")

    messages: list[LlmContextMessage] = list(request.messages)
    usage = LlmUsage(input_tokens=0, output_tokens=0)

    try:
        async with asyncio.timeout(settings.agent_run_timeout):
            for step in range(1, max_steps + 1):
                response: LlmResponse | None = None

                try:
                    async with aclosing(
                        provider.stream(
                            LlmRequest(
                                messages=tuple(messages),
                                tools=registry.definitions,
                            )
                        )
                    ) as provider_stream:
                        async for event in provider_stream:
                            if response is not None:
                                raise LlmProviderError(
                                    "Language model emitted an event after response completion"
                                )

                            if isinstance(event, LlmTextDelta):
                                await publish_agent_stream_event(
                                    event_sink,
                                    event,
                                )
                                continue

                            if isinstance(event, LlmModelResponseCompleted):
                                response = event.response
                                continue

                            raise LlmProviderError(
                                "Language model returned an unsupported stream event"
                            )

                        if response is None:
                            raise LlmProviderError(
                                "Language model stream ended without a completed response"
                            )
                except LlmOutputTruncatedError as exc:
                    if exc.usage is not None:
                        trace.record_model_response(
                            node="agent_loop",
                            usage=exc.usage,
                        )
                    raise

                trace.record_model_response(
                    node="agent_loop",
                    usage=response.usage,
                )
                usage = trace.usage

                # 先计算有没有超过预算再调用工具 否则预算已超时仍可能产生副作用
                if usage.total_tokens > max_total_tokens:
                    raise AgentTokenBudgetExceededError(
                        max_total_tokens=max_total_tokens,
                        input_tokens=usage.input_tokens,
                        output_tokens=usage.output_tokens,
                        steps=step,
                    )

                if response.message is not None:
                    estimated_cost_usd = (
                        pricing.estimate_cost(usage) if pricing is not None else None
                    )
                    return AgentRunResult(
                        message=response.message,
                        steps=step,
                        usage=usage,
                        estimated_cost_usd=estimated_cost_usd,
                    )

                tool_calls = response.tool_calls

                if len(tool_calls) > max_tool_calls_per_step:
                    raise AgentToolCallLimitError(
                        max_tool_calls=max_tool_calls_per_step,
                        actual_tool_calls=len(tool_calls),
                    )

                call_ids = [call.id for call in tool_calls]
                if len(call_ids) != len(set(call_ids)):
                    raise LlmProviderError("Language model returned duplicate tool call ids")

                tools = [registry.get(call.name) for call in tool_calls]

                if step == max_steps:
                    raise AgentMaxStepsReachedError(max_steps)

                prepared_calls = list(zip(tool_calls, tools, strict=True))
                for call, tool in prepared_calls:
                    validation_started_at = datetime.now(UTC)
                    validation_started_monotonic = time.perf_counter()

                    try:
                        await tool.validate(call, context)
                    except asyncio.CancelledError:
                        await publish_agent_stream_event(
                            event_sink,
                            ToolFailedEvent(
                                step=step,
                                call_id=call.id,
                                tool_name=call.name,
                                phase="validation",
                                error_code="cancelled",
                                duration_ms=_elapsed_ms(validation_started_monotonic),
                            ),
                        )

                        trace.record_tool(
                            call_id=call.id,
                            tool_name=call.name,
                            status="failed",
                            error_code="cancelled",
                            started_at=validation_started_at,
                            started_monotonic=validation_started_monotonic,
                        )
                        raise
                    except ToolError as exc:
                        await publish_agent_stream_event(
                            event_sink,
                            ToolFailedEvent(
                                step=step,
                                call_id=call.id,
                                tool_name=call.name,
                                phase="validation",
                                error_code=exc.code,
                                duration_ms=_elapsed_ms(validation_started_monotonic),
                            ),
                        )
                        trace.record_tool(
                            call_id=call.id,
                            tool_name=call.name,
                            status="failed",
                            error_code=exc.code,
                            started_at=validation_started_at,
                            started_monotonic=validation_started_monotonic,
                        )
                        raise
                    except Exception:
                        await publish_agent_stream_event(
                            event_sink,
                            ToolFailedEvent(
                                step=step,
                                call_id=call.id,
                                tool_name=call.name,
                                phase="validation",
                                error_code="tool_execution_error",
                                duration_ms=_elapsed_ms(validation_started_monotonic),
                            ),
                        )
                        trace.record_tool(
                            call_id=call.id,
                            tool_name=call.name,
                            status="failed",
                            error_code="tool_execution_error",
                            started_at=validation_started_at,
                            started_monotonic=validation_started_monotonic,
                        )
                        raise

                should_run_parallel = len(prepared_calls) > 1 and all(
                    tool.parallel_safe for _, tool in prepared_calls
                )

                if should_run_parallel:
                    tool_results = await _execute_parallel_tools(
                        prepared_calls,
                        step=step,
                        context=context,
                        trace=trace,
                        event_sink=event_sink,
                    )
                else:
                    tool_results = await _execute_serial_tools(
                        prepared_calls,
                        step=step,
                        context=context,
                        trace=trace,
                        event_sink=event_sink,
                    )

                messages.append(LlmToolCallsMessage(tool_calls=tool_calls))
                messages.extend(LlmToolResultMessage(tool_result=result) for result in tool_results)
        raise AssertionError("agent loop exited without a terminal state")
    except TimeoutError as exc:
        raise LlmTimeoutError("Agent run timed out") from exc

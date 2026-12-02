import asyncio
import time
from collections import Counter
from collections.abc import AsyncGenerator, Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from app.agent.context import AgentRuntimeContext
from app.agent.contracts import ToolCall, ToolDefinition, ToolResult
from app.agent.events import AgentStreamEvent
from app.agent.orchestrator import AgentRunResult, run_agent
from app.agent.tools.registry import ToolRegistry
from app.agent.trace import AgentRunTrace
from app.llm.contracts import (
    LlmMessage,
    LlmModelResponseCompleted,
    LlmPricing,
    LlmRequest,
    LlmResponse,
    LlmUsage,
)

type ScriptedProviderStep = LlmResponse | Exception
type ToolBehavior = Callable[
    [ToolCall, AgentRuntimeContext],
    Awaitable[ToolResult],
]
type ValidationErrorFactory = Callable[[], Exception]

FIXED_TIME = datetime(2026, 12, 2, 4, 0, tzinfo=UTC)
FIXED_PRICING = LlmPricing(
    input_usd_per_million=Decimal(1),
    output_usd_per_million=Decimal(2),
)


@dataclass(frozen=True, slots=True)
class ToolTraceObservation:
    call_id: str
    tool_name: str
    status: Literal["success", "error", "failed"]
    error_code: str | None


@dataclass(frozen=True, slots=True)
class ExpectedObservation:
    outcome: Literal["completed", "raised", "cancelled"]
    steps: int
    input_tokens: int
    output_tokens: int
    error_type: type[BaseException] | None = None
    error_code: str | None = None
    text_contains: tuple[str, ...] = ()
    forbidden_text: tuple[str, ...] = ()
    forbidden_in_observation: tuple[str, ...] = ()
    tool_calls: tuple[ToolTraceObservation, ...] = ()
    provider_calls: int = 1
    event_types: tuple[str, ...] | None = None
    event_counts: tuple[tuple[str, int], ...] = ()


@dataclass(frozen=True, slots=True)
class EvalCase:
    case_id: str
    question: str
    provider_steps: tuple[ScriptedProviderStep, ...]
    tools_factory: Callable[[], tuple["ScriptedTool", ...]]
    expected: ExpectedObservation
    max_steps: int = 4
    max_total_tokens: int = 1_000
    max_tool_calls_per_step: int = 4
    pricing: LlmPricing = FIXED_PRICING


@dataclass(frozen=True, slots=True)
class EvalObservation:
    outcome: Literal["completed", "raised", "cancelled"]
    error_type: type[BaseException] | None
    error_code: str | None
    text: str | None
    steps: int
    usage: LlmUsage
    estimated_cost_usd: Decimal
    provider_calls: int
    tool_calls: tuple[ToolTraceObservation, ...]
    event_types: tuple[str, ...]
    duration_ms: int


class ScriptedProvider:
    model = "eval-scripted"

    def __init__(self, steps: tuple[ScriptedProviderStep, ...]) -> None:
        self._steps = iter(steps)
        self.requests: list[LlmRequest] = []

    def _take(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)

        try:
            step = next(self._steps)
        except StopIteration as exc:
            raise AssertionError("provider script ended unexpectedly") from exc

        if isinstance(step, Exception):
            raise step

        return step

    async def complete(self, request: LlmRequest) -> LlmResponse:
        return self._take(request)

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmModelResponseCompleted, None]:
        response = self._take(request)
        yield LlmModelResponseCompleted(response=response)


class ScriptedTool:
    def __init__(
        self,
        *,
        definition: ToolDefinition,
        behavior: ToolBehavior,
        parallel_safe: bool = True,
        validation_error_factory: ValidationErrorFactory | None = None,
    ) -> None:
        self.definition = definition
        self.parallel_safe = parallel_safe
        self._behavior = behavior
        self._validation_error_factory = validation_error_factory
        self.validations: list[ToolCall] = []
        self.calls: list[ToolCall] = []

    async def validate(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> None:
        del context
        self.validations.append(call)

        if self._validation_error_factory is not None:
            raise self._validation_error_factory()

    async def execute(
        self,
        call: ToolCall,
        context: AgentRuntimeContext,
    ) -> ToolResult:
        self.calls.append(call)
        return await self._behavior(call, context)


def success_result(
    call: ToolCall,
    *,
    data: dict[str, object],
    source: str,
) -> ToolResult:
    return ToolResult(
        call_id=call.id,
        name=call.name,
        status="success",
        data=data,
        source=source,
        observed_at=FIXED_TIME,
    )


def domain_error_result(
    call: ToolCall,
    *,
    error_code: str,
) -> ToolResult:
    return ToolResult(
        call_id=call.id,
        name=call.name,
        status="error",
        error_code=error_code,
    )


async def run_eval_case(case: EvalCase) -> EvalObservation:
    provider = ScriptedProvider(case.provider_steps)
    tools = case.tools_factory()
    registry = ToolRegistry(tools)
    trace = AgentRunTrace()
    events: list[AgentStreamEvent] = []

    async def collect_event(event: AgentStreamEvent) -> None:
        events.append(event)

    result: AgentRunResult | None = None
    error_type: type[BaseException] | None = None
    error_code: str | None = None
    started = time.perf_counter()

    try:
        result = await run_agent(
            provider,
            registry,
            LlmRequest(
                messages=(
                    LlmMessage(
                        role="user",
                        content=case.question,
                    ),
                )
            ),
            AgentRuntimeContext(
                user_id=UUID("11111111-1111-1111-1111-111111111111"),
                conversation_id=UUID("22222222-2222-2222-2222-222222222222"),
                current_time=FIXED_TIME,
                timezone="Asia/Shanghai",
            ),
            max_steps=case.max_steps,
            max_total_tokens=case.max_total_tokens,
            pricing=case.pricing,
            trace=trace,
            max_tool_calls_per_step=case.max_tool_calls_per_step,
            event_sink=collect_event,
        )
    except asyncio.CancelledError:
        outcome = "cancelled"
        error_type = asyncio.CancelledError
    except Exception as exc:  # noqa: BLE001 - eval records any terminal runtime failure
        outcome = "raised"
        error_type = type(exc)
        code = getattr(exc, "code", None)
        error_code = code if isinstance(code, str) else None
    else:
        outcome = "completed"

    duration_ms = max(
        0,
        round((time.perf_counter() - started) * 1_000),
    )
    event_types = tuple(type(event).__name__ for event in events)
    estimated_cost_usd = (
        result.estimated_cost_usd
        if result is not None and result.estimated_cost_usd is not None
        else case.pricing.estimate_cost(trace.usage)
    )

    return EvalObservation(
        outcome=outcome,
        error_type=error_type,
        error_code=error_code,
        text=result.message.content if result is not None else None,
        steps=trace.steps,
        usage=trace.usage,
        estimated_cost_usd=estimated_cost_usd,
        provider_calls=len(provider.requests),
        tool_calls=tuple(
            ToolTraceObservation(
                call_id=tool_trace.call_id,
                tool_name=tool_trace.tool_name,
                status=tool_trace.status,
                error_code=tool_trace.error_code,
            )
            for tool_trace in trace.tool_calls
        ),
        event_types=event_types,
        duration_ms=duration_ms,
    )


def grade_eval(case: EvalCase, actual: EvalObservation) -> None:
    expected = case.expected
    expected_usage = LlmUsage(
        input_tokens=expected.input_tokens,
        output_tokens=expected.output_tokens,
    )
    failures: list[str] = []

    if actual.outcome != expected.outcome:
        failures.append(f"outcome: expected {expected.outcome}, got {actual.outcome}")

    if actual.error_type is not expected.error_type:
        failures.append(f"error_type: expected {expected.error_type}, got {actual.error_type}")

    if actual.error_code != expected.error_code:
        failures.append(f"error_code: expected {expected.error_code}, got {actual.error_code}")

    if actual.steps != expected.steps:
        failures.append(f"steps: expected {expected.steps}, got {actual.steps}")

    if actual.usage != expected_usage:
        failures.append(f"usage: expected {expected_usage}, got {actual.usage}")

    expected_cost = case.pricing.estimate_cost(expected_usage)
    if actual.estimated_cost_usd != expected_cost:
        failures.append(f"cost: expected {expected_cost}, got {actual.estimated_cost_usd}")

    if actual.provider_calls != expected.provider_calls:
        failures.append(
            f"provider_calls: expected {expected.provider_calls}, got {actual.provider_calls}"
        )

    if actual.tool_calls != expected.tool_calls:
        failures.append(f"tool_calls: expected {expected.tool_calls}, got {actual.tool_calls}")

    if expected.event_types is not None and actual.event_types != expected.event_types:
        failures.append(f"event order: expected {expected.event_types}, got {actual.event_types}")

    actual_event_counts = tuple(sorted(Counter(actual.event_types).items()))
    if actual_event_counts != expected.event_counts:
        failures.append(
            f"event counts: expected {expected.event_counts}, got {actual_event_counts}"
        )

    for fragment in expected.text_contains:
        if actual.text is None or fragment not in actual.text:
            failures.append(f"missing required text: {fragment!r}")

    for fragment in expected.forbidden_text:
        if actual.text is not None and fragment in actual.text:
            failures.append(f"forbidden output text: {fragment!r}")

    observation_repr = repr(actual)
    for fragment in expected.forbidden_in_observation:
        if fragment in observation_repr:
            failures.append(f"observation leaked forbidden data: {fragment!r}")

    if actual.duration_ms < 0:
        failures.append(f"invalid duration: {actual.duration_ms}")

    if failures:
        detail = "\n".join(f"- {failure}" for failure in failures)
        raise AssertionError(f"{case.case_id} failed:\n{detail}")


def format_eval_line(case_id: str, actual: EvalObservation) -> str:
    failure = ""
    if actual.error_type is not None:
        failure = f" error={actual.error_type.__name__}"
        if actual.error_code is not None:
            failure += f"/{actual.error_code}"

    return (
        f"{case_id}: {actual.outcome}{failure}"
        f" steps={actual.steps}"
        f" tokens={actual.usage.total_tokens}"
        f" cost_usd={actual.estimated_cost_usd:.8f}"
        f" tools={len(actual.tool_calls)}"
        f" duration_ms={actual.duration_ms}"
    )

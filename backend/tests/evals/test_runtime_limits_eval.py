import asyncio
from collections.abc import AsyncGenerator
from decimal import Decimal
from uuid import UUID

import pytest

from app.agent.context import AgentRuntimeContext
from app.agent.orchestrator import run_agent
from app.agent.tools.registry import ToolRegistry
from app.agent.trace import AgentRunTrace
from app.core.config import settings
from app.llm.contracts import (
    LlmAssistantMessage,
    LlmMessage,
    LlmModelResponseCompleted,
    LlmRequest,
    LlmResponse,
    LlmUsage,
)
from app.llm.errors import LlmTimeoutError
from tests.evals.dataset import EvalCaseId
from tests.evals.harness import FIXED_TIME
from tests.evals.report import record_eval_metrics

TEST_CONTEXT = AgentRuntimeContext(
    user_id=UUID("11111111-1111-1111-1111-111111111111"),
    conversation_id=UUID("22222222-2222-2222-2222-222222222222"),
    current_time=FIXED_TIME,
    timezone="Asia/Shanghai",
)
TEST_REQUEST = LlmRequest(
    messages=(
        LlmMessage(
            role="user",
            content="生成一个行程。",
        ),
    )
)


class BlockingProvider:
    model = "eval-blocking"

    def __init__(self) -> None:
        self.started = asyncio.Event()
        self.requests: list[LlmRequest] = []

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
        yield LlmModelResponseCompleted(
            response=LlmResponse(
                message=LlmAssistantMessage(content="unreachable"),
                usage=LlmUsage(input_tokens=1, output_tokens=1),
            )
        )


class SlowProvider:
    model = "eval-slow"

    def __init__(self) -> None:
        self.requests: list[LlmRequest] = []

    async def complete(self, request: LlmRequest) -> LlmResponse:
        self.requests.append(request)
        await asyncio.sleep(0.05)
        return LlmResponse(
            message=LlmAssistantMessage(content="too late"),
            usage=LlmUsage(input_tokens=1, output_tokens=1),
        )

    async def stream(
        self,
        request: LlmRequest,
    ) -> AsyncGenerator[LlmModelResponseCompleted, None]:
        response = await self.complete(request)
        yield LlmModelResponseCompleted(response=response)


@pytest.mark.anyio
async def test_agent_cancellation_is_terminal() -> None:
    provider = BlockingProvider()
    trace = AgentRunTrace()
    task = asyncio.create_task(
        run_agent(
            provider,
            ToolRegistry([]),
            TEST_REQUEST,
            TEST_CONTEXT,
            max_steps=2,
            max_total_tokens=1_000,
            trace=trace,
            max_tool_calls_per_step=1,
        )
    )

    await provider.started.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task

    record_eval_metrics(
        EvalCaseId.AGENT_CANCELLATION_IS_TERMINAL.value,
        tokens=0,
        estimated_cost_usd=Decimal(0),
        provider_calls=1,
        tool_calls=0,
    )

    assert len(provider.requests) == 1
    assert trace.steps == 0
    assert trace.tool_calls == []


@pytest.mark.anyio
async def test_agent_deadline_is_bounded(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "agent_run_timeout", 0.005)
    provider = SlowProvider()
    trace = AgentRunTrace()

    with pytest.raises(LlmTimeoutError, match="Agent run timed out"):
        await run_agent(
            provider,
            ToolRegistry([]),
            TEST_REQUEST,
            TEST_CONTEXT,
            max_steps=2,
            max_total_tokens=1_000,
            trace=trace,
            max_tool_calls_per_step=1,
        )

    record_eval_metrics(
        EvalCaseId.AGENT_DEADLINE_IS_BOUNDED.value,
        tokens=0,
        estimated_cost_usd=Decimal(0),
        provider_calls=1,
        tool_calls=0,
    )

    assert len(provider.requests) == 1
    assert trace.steps == 0
    assert trace.tool_calls == []

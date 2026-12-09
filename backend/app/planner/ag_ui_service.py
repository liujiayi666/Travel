import asyncio
import time
import uuid
from collections.abc import AsyncGenerator
from decimal import Decimal

from ag_ui.core import (
    AssistantMessage as AGUIAssistantMessage,
)
from ag_ui.core import (
    BaseEvent,
    MessagesSnapshotEvent,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedEvent,
    TextMessageContentEvent,
)
from ag_ui.core import (
    UserMessage as AGUIUserMessage,
)
from ag_ui_langgraph import LangGraphAgent
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.errors import attach_agent_run_id
from app.agent.trace import AgentRunTrace
from app.agent.trace_service import create_agent_run
from app.conversations.service import (
    PreparedConversationRun,
    failure_code,
    persist_cancelled_run_safely,
    persist_exchange,
    persist_failed_run_safely,
    release_conversation_lease_safely,
)
from app.core.config import settings
from app.llm.contracts import LlmPricing, LlmUsage
from app.llm_langchain.errors import (
    LangChainResponseError,
    LangChainTimeoutError,
)
from app.planner.ag_ui_mapper import ConversationAgUiMapper


def latest_ag_ui_user_content(input_data: RunAgentInput) -> str:
    for message in reversed(input_data.messages):
        if isinstance(message, AGUIUserMessage):
            if not isinstance(message.content, str) or not message.content.strip():
                raise ValueError("The latest user message must contain text")
            return message.content.strip()
    raise ValueError("RunAgentInput must contain a user message")


def _current_pricing() -> LlmPricing | None:
    if (
        settings.llm_input_cost_per_million_usd is None
        or settings.llm_output_cost_per_million_usd is None
    ):
        return None

    return LlmPricing(
        input_usd_per_million=settings.llm_input_cost_per_million_usd,
        output_usd_per_million=settings.llm_output_cost_per_million_usd,
    )


def _estimate_cost(
    trace: AgentRunTrace,
    pricing: LlmPricing | None,
) -> Decimal | None:
    return pricing.estimate_cost(trace.usage) if pricing is not None else None


def _elapsed_ms(started_monotonic: float) -> int:
    return max(0, round((time.perf_counter() - started_monotonic) * 1000))


def _record_usage(trace: AgentRunTrace, usage: list | None) -> None:
    if not usage:
        return

    trace.record_model_response(
        node="planner_chat_llm",
        usage=LlmUsage(
            input_tokens=sum(item.input_tokens or 0 for item in usage),
            output_tokens=sum(item.output_tokens or 0 for item in usage),
        ),
    )


async def stream_planner_chat_ag_ui(
    session: AsyncSession,
    agent: LangGraphAgent,
    *,
    prepared: PreparedConversationRun,
    protocol_run_id: str,
    provider_name: str,
    model_name: str,
) -> AsyncGenerator[BaseEvent, None]:
    trace = AgentRunTrace()
    started_monotonic = time.perf_counter()
    pricing = _current_pricing()
    agent_run_id: uuid.UUID | None = None
    snapshot_content: str | None = None
    streamed_content: list[str] = []
    mapper = ConversationAgUiMapper()

    try:
        agent_run = await create_agent_run(
            session,
            user_id=prepared.runtime_context.user_id,
            conversation_id=prepared.conversation.id,
            provider_name=provider_name,
            model=model_name,
        )
        agent_run_id = agent_run.id

        run_input = RunAgentInput(
            thread_id=str(prepared.conversation.id),
            run_id=protocol_run_id,
            messages=mapper.to_run_messages(
                prepared.history_messages,
                current_content=prepared.content,
                current_message_id=uuid.uuid4(),
            ),
            tools=[],
            context=[],
            state={},
            forwarded_props={},
        )

        async with asyncio.timeout(settings.agent_run_timeout):
            async for event in agent.clone().run(run_input):
                if isinstance(event, TextMessageContentEvent):
                    streamed_content.append(event.delta)

                if isinstance(event, MessagesSnapshotEvent):
                    for message in reversed(event.messages):
                        if isinstance(message, AGUIAssistantMessage):
                            snapshot_content = message.content
                            break

                if isinstance(event, RunErrorEvent):
                    _record_usage(trace, event.usage)
                    failure = LangChainResponseError("AG-UI run failed")
                    attach_agent_run_id(failure, agent_run_id)
                    duration_ms = _elapsed_ms(started_monotonic)
                    await persist_failed_run_safely(
                        session,
                        agent_run_id=agent_run_id,
                        failure_code_value=event.code or "agent_run_error",
                        trace=trace,
                        duration_ms=duration_ms,
                        estimated_cost_usd=_estimate_cost(trace, pricing),
                    )
                    yield RunErrorEvent(
                        type=event.type,
                        code="agent_run_error",
                        message="The agent could not complete the response.",
                        usage=event.usage,
                    )
                    return

                if isinstance(event, RunFinishedEvent):
                    content = snapshot_content or "".join(streamed_content)
                    if not content:
                        raise LangChainResponseError("AG-UI run completed without assistant text")

                    _record_usage(trace, event.usage)

                    duration_ms = _elapsed_ms(started_monotonic)
                    estimated_cost = (
                        pricing.estimate_cost(trace.usage) if pricing is not None else None
                    )
                    user_message, assistant_message = await persist_exchange(
                        session,
                        conversation_id=prepared.conversation.id,
                        lease_token=prepared.lease_token,
                        content=prepared.content,
                        assistant_content=content,
                        agent_run_id=agent_run_id,
                        trace=trace,
                        duration_ms=duration_ms,
                        estimated_cost_usd=estimated_cost,
                    )

                    yield MessagesSnapshotEvent(
                        metadata={"source": "conversation-service"},
                        messages=[
                            *(mapper.to_agui(message) for message in prepared.history_messages),
                            mapper.to_agui(user_message),
                            mapper.to_agui(assistant_message),
                        ],
                    )
                    yield event
                    return

                yield event

        raise LangChainResponseError("AG-UI run ended without a terminal event")

    except asyncio.CancelledError as exc:
        duration_ms = _elapsed_ms(started_monotonic)
        attach_agent_run_id(exc, agent_run_id)
        await persist_cancelled_run_safely(
            session,
            agent_run_id=agent_run_id,
            trace=trace,
            duration_ms=duration_ms,
            estimated_cost_usd=_estimate_cost(trace, pricing),
        )
        raise

    except Exception as exc:  # noqa: BLE001 - convert producer failure into RUN_ERROR
        failure: Exception = (
            LangChainTimeoutError("AG-UI run timed out") if isinstance(exc, TimeoutError) else exc
        )
        attach_agent_run_id(failure, agent_run_id)
        duration_ms = _elapsed_ms(started_monotonic)
        await persist_failed_run_safely(
            session,
            agent_run_id=agent_run_id,
            failure_code_value=failure_code(failure),
            trace=trace,
            duration_ms=duration_ms,
            estimated_cost_usd=_estimate_cost(trace, pricing),
        )
        yield RunErrorEvent(
            code=failure_code(failure),
            message="The agent could not complete the response.",
        )

    finally:
        await release_conversation_lease_safely(
            session,
            conversation_id=prepared.conversation.id,
            lease_token=prepared.lease_token,
        )

import asyncio
import logging
import time
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, cast

from langchain_core.messages import AIMessage, HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.errors import attach_agent_run_id
from app.agent.trace import AgentRunTrace
from app.agent.trace_service import create_agent_run
from app.conversations.models import Message
from app.conversations.service import (
    failure_code,
    persist_cancelled_run_safely,
    persist_exchange,
    persist_failed_run_safely,
    prepare_conversation_run,
    release_conversation_lease_safely,
)
from app.core.config import settings
from app.llm.contracts import LlmAssistantMessage, LlmPricing, LlmUsage
from app.llm.errors import LlmTimeoutError
from app.llm_langchain.factory import ChatRuntime
from app.planner.config import planner_settings
from app.planner.context import PlannerContext
from app.planner.messages import bound_conversation_messages
from app.planner.models import (
    RequestAssumption,
    RequirementGateResult,
    TravelPlan,
    ValidationIssue,
)
from app.planner.state import TravelState

logger = logging.getLogger(__name__)
type PlanningStatus = Literal[
    "completed",
    "completed_with_warnings",
    "needs_clarification",
]


@dataclass(frozen=True)
class PlannerRunResult:
    run_id: uuid.UUID
    message: LlmAssistantMessage
    status: PlanningStatus
    plan: TravelPlan | None
    assumptions: tuple[RequestAssumption, ...]
    warnings: tuple[ValidationIssue, ...]
    usage: LlmUsage
    user_message: Message
    assistant_message: Message


async def send_planner_message(
    session: AsyncSession,
    *,
    chat_runtime: ChatRuntime,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    content: str,
    graph,
) -> PlannerRunResult:
    prepared = await prepare_conversation_run(
        session,
        user_id=user_id,
        conversation_id=conversation_id,
        content=content,
    )
    planner_settings.validate_provider_output_limit(chat_runtime.max_output_tokens)
    trace = AgentRunTrace()
    started_monotonic = time.perf_counter()
    agent_run_id: uuid.UUID | None = None
    pricing = _current_pricing()

    try:
        agent_run = await create_agent_run(
            session,
            user_id=user_id,
            conversation_id=conversation_id,
            provider_name=chat_runtime.provider,
            model=chat_runtime.model.model_name,
        )
        agent_run_id = agent_run.id

        logger.info(
            "planner_run.started",
            extra={
                "run_id": agent_run_id,
                "conversation_id": conversation_id,
                "user_id": user_id,
                "provider": chat_runtime.provider,
                "model": chat_runtime.model.model_name,
            },
        )

        graph_config = {
            "configurable": {"thread_id": str(conversation_id)},
            "run_name": "travel-planner-run",
            "tags": ["travel-planner"],
            "metadata": {
                "agent_run_id": str(agent_run_id),
                "conversation_id": str(conversation_id),
                "provider": chat_runtime.provider,
                "model": chat_runtime.model.model_name,
            },
        }
        checkpoint_snapshot = await graph.aget_state(graph_config)
        checkpoint_values = checkpoint_snapshot.values or {}
        saved_history = checkpoint_values.get("history")
        saved_last_message_id = checkpoint_values.get("history_last_message_id")
        latest_db_message_id = (
            str(prepared.history_messages[-1].id) if prepared.history_messages else None
        )
        if saved_history is not None and saved_last_message_id == latest_db_message_id:
            conversation_history = tuple(saved_history)
        else:
            conversation_history = bound_conversation_messages(
                prepared.history_messages,
                max_chars=settings.chat_context_max_chars * 4,
            )

        context = PlannerContext(
            chat_model=chat_runtime.model,
            langchain_provider=chat_runtime.provider,
            current_time=prepared.runtime_context.current_time,
            timezone=prepared.runtime_context.timezone,
            trace=trace,
            planner_settings=planner_settings,
            user_id=user_id,
            max_context_chars=settings.chat_context_max_chars,
            max_output_tokens=chat_runtime.max_output_tokens,
            history=conversation_history,
            max_total_tokens=settings.agent_max_total_tokens,
        )

        async with asyncio.timeout(settings.agent_run_timeout):
            raw_state = await graph.ainvoke(
                {
                    "user_message": content,
                    "history": context.history,
                    "request_draft": None,
                    "durable_preferences": None,
                    "requirements": None,
                    "plan": None,
                    "plan_issues": (),
                    "final_message": "",
                    "is_travel_planning": False,
                },
                config=graph_config,
                context=context,
            )
            if not isinstance(raw_state, dict):
                raise TypeError("Planner graph returned an invalid state container")
            state = cast(TravelState, raw_state)
            planner_scope = "travel_planning" if state.get("is_travel_planning") else "out_of_scope"
            status, message, plan, assumptions, warnings = _map_terminal_state(state)
        duration_ms = _elapsed_ms(started_monotonic)
        estimated_cost = pricing.estimate_cost(trace.usage) if pricing is not None else None

        user_message, assistant_message = await persist_exchange(
            session,
            conversation_id=conversation_id,
            lease_token=prepared.lease_token,
            content=content,
            assistant_content=message.content,
            agent_run_id=agent_run_id,
            trace=trace,
            duration_ms=duration_ms,
            estimated_cost_usd=estimated_cost,
        )

        # Commit the rolling context only after the SQL conversation exchange succeeds.
        checkpoint_history = tuple(state.get("history", context.history))
        try:
            await graph.aupdate_state(
                graph_config,
                {
                    "history": (
                        *checkpoint_history,
                        HumanMessage(content=content, id=str(user_message.id)),
                        AIMessage(content=message.content, id=str(assistant_message.id)),
                    ),
                    "history_last_message_id": str(assistant_message.id),
                },
            )
        except Exception:
            logger.warning(
                "planner_checkpoint.history_update_failed",
                extra={"conversation_id": conversation_id, "run_id": agent_run_id},
                exc_info=True,
            )

        logger.info(
            "planner_run.completed",
            extra={
                "run_id": agent_run_id,
                "conversation_id": conversation_id,
                "user_id": user_id,
                "status": status,
                "planner_scope": planner_scope,
                "steps": trace.steps,
                "input_tokens": trace.usage.input_tokens,
                "output_tokens": trace.usage.output_tokens,
                "duration_ms": duration_ms,
                "estimated_cost_usd": estimated_cost,
            },
        )

        return PlannerRunResult(
            run_id=agent_run_id,
            message=message,
            status=status,
            plan=plan,
            assumptions=assumptions,
            warnings=warnings,
            usage=trace.usage,
            user_message=user_message,
            assistant_message=assistant_message,
        )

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
    except Exception as exc:
        failure: Exception = (
            LlmTimeoutError("Agent run timed out") if isinstance(exc, TimeoutError) else exc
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
        logger.warning(
            "planner_run.failed",
            extra={
                "run_id": agent_run_id,
                "conversation_id": conversation_id,
                "user_id": user_id,
                "failure_code": failure_code(failure),
                "error_type": type(exc).__name__,
                "duration_ms": duration_ms,
            },
        )
        if failure is exc:
            raise
        raise failure from exc
    finally:
        await release_conversation_lease_safely(
            session,
            conversation_id=conversation_id,
            lease_token=prepared.lease_token,
        )


def _map_terminal_state(
    state: TravelState,
) -> tuple[
    PlanningStatus,
    LlmAssistantMessage,
    TravelPlan | None,
    tuple[RequestAssumption, ...],
    tuple[ValidationIssue, ...],
]:
    final_message = state.get("final_message")
    if not isinstance(final_message, str) or not final_message.strip():
        raise RuntimeError("Planner graph completed without a final message")

    if not state.get("is_travel_planning"):
        return (
            "completed",
            LlmAssistantMessage(role="assistant", content=final_message),
            None,
            (),
            (),
        )

    requirements = state.get("requirements")
    if not isinstance(requirements, RequirementGateResult):
        raise TypeError("Planner graph completed without requirement results")

    plan_issues = state.get("plan_issues") or ()
    plan = state.get("plan")
    if plan is not None and not isinstance(plan, TravelPlan):
        raise RuntimeError("Planner graph returned an invalid TravelPlan")

    warnings = _dedupe_issues(
        (
            *requirements.warnings,
            *plan_issues,
        )
    )
    if requirements.status == "needs_clarification":
        status: PlanningStatus = "needs_clarification"
    else:
        status = "completed_with_warnings" if warnings else "completed"

    return (
        status,
        LlmAssistantMessage(
            role="assistant",
            content=final_message,
        ),
        plan,
        requirements.assumptions,
        warnings,
    )


def _dedupe_issues(
    issues: tuple[ValidationIssue, ...],
) -> tuple[ValidationIssue, ...]:
    return tuple({(issue.code, issue.message): issue for issue in issues}.values())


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

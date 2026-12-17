import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncGenerator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from ag_ui.core import (
    BaseEvent,
    MessagesSnapshotEvent,
    ResumeEntry,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedCancelledOutcome,
    RunFinishedEvent,
    RunStartedEvent,
    StepFinishedEvent,
    StepStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    ToolCallArgsEvent,
    ToolCallEndEvent,
    ToolCallResultEvent,
    ToolCallStartEvent,
)
from ag_ui.core import UserMessage as AGUIUserMessage
from ag_ui_langgraph.utils import langchain_messages_to_agui
from langchain.agents.middleware.model_call_limit import (
    ModelCallLimitExceededError,
)
from langchain.agents.middleware.tool_call_limit import (
    ToolCallLimitExceededError,
)
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    RemoveMessage,
    ToolMessage,
)
from langchain_core.runnables import RunnableConfig
from langchain_core.tools import BaseTool
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command
from langgraph.types import Interrupt as LangGraphInterrupt
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.interrupts import build_interrupt_finish_event
from app.agents.concierge.planner_adapter import (
    BudgetDecision,
    LangGraphPlannerRunner,
    PlannerOutcome,
    get_concierge_planner_graph,
)
from app.agents.concierge.service import ActiveConciergeRun
from app.agents.concierge.state import ConciergeState
from app.agents.planner.config import planner_settings
from app.agents.planner.preview import ItineraryPreviewArtifact, build_itinerary_preview
from app.agents.run_registry import RunControl
from app.agents.trace import AgentRunTrace
from app.conversations.models import Message
from app.conversations.service import (
    failure_code,
    list_messages,
    persist_cancelled_exchange,
    persist_cancelled_run_safely,
    persist_exchange,
    persist_failed_run_safely,
    persist_interrupted_run_safely,
    release_conversation_lease_safely,
)
from app.core.config import settings
from app.llm_langchain.factory import ChatRuntime, structured_output_config
from app.tools.places import PlacesProvider
from app.tools.registry import CONCIERGE_TOOLS
from app.tools.weather import WeatherProvider

logger = logging.getLogger(__name__)

PLANNER_STEP_NAME = "travel_planning"
PLANNER_STEP_LABEL = "Planning your itinerary…"
USER_FACING_STREAM_NODES = frozenset({"respond", "present_planner_result"})
FINAL_TEXT_CHUNK_SIZE = 6
FINAL_TEXT_CHUNK_DELAY_SECONDS = 0.012


def _is_user_facing_stream_metadata(metadata: object) -> bool:
    """Allow only graph nodes that produce output intended for the user."""
    if not isinstance(metadata, Mapping):
        return False

    node_name = metadata.get("langgraph_node")
    return isinstance(node_name, str) and node_name in USER_FACING_STREAM_NODES


@dataclass(frozen=True, slots=True)
class ConciergeResumeInput:
    content: str
    user_message_id: uuid.UUID
    resume_value: Any


class ConciergeResumeError(ValueError):
    pass


class ConciergeResumeConflictError(ConciergeResumeError):
    pass


class ConciergeResumeInputError(ConciergeResumeError):
    pass


ConciergeGraph = CompiledStateGraph[
    ConciergeState,  # state
    ConciergeContext,
    ConciergeState,  # input
    ConciergeState,  # output
]


def _interrupt_reason(
    interrupt: LangGraphInterrupt,
) -> str | None:
    raw = interrupt.value
    if not isinstance(raw, dict):
        return None
    reason = raw.get("reason")
    return reason if isinstance(reason, str) else None


def _resume_value_from_entry(
    entry: ResumeEntry,
    interrupt: LangGraphInterrupt,
) -> Any:
    reason = _interrupt_reason(interrupt)

    if entry.status == "cancelled":
        if reason != "budget_conflict":
            raise ConciergeResumeInputError("Cancelled resume is not supported for this interrupt")

        return {"action": "cancel"}

    payload = entry.payload

    if reason == "budget_conflict":
        if payload is None:
            raise ConciergeResumeInputError("Budget conflict requires a resume payload")

        try:
            BudgetDecision.model_validate(payload)
        except ValidationError as exc:
            raise ConciergeResumeInputError("Invalid budget decision") from exc

    return payload


async def load_concierge_resume_input(
    graph: ConciergeGraph,
    *,
    user_id: uuid.UUID,
    input_data: RunAgentInput,
) -> ConciergeResumeInput:
    entries = list(input_data.resume or ())
    if not entries:
        raise ConciergeResumeInputError("Resume entries are required")

    config = _run_config(
        user_id=user_id,
        client_thread_id=input_data.thread_id,
        run_id=input_data.run_id,
    )
    snapshot = await graph.aget_state(config)
    interrupts = tuple(
        getattr(snapshot, "interrupts", ()),
    )

    if not interrupts:
        raise ConciergeResumeConflictError("No active interrupt exists for this conversation")

    if len(interrupts) != 1 or len(entries) != 1:
        raise ConciergeResumeInputError(
            "Exactly one active interrupt and one resume entry are supported"
        )

    active_interrupt = interrupts[0]
    entry = entries[0]

    if entry.interrupt_id != active_interrupt.id:
        raise ConciergeResumeConflictError("interruptId does not match the active interrupt")

    resume_value = _resume_value_from_entry(
        entry,
        active_interrupt,
    )

    values = snapshot.values if isinstance(snapshot.values, dict) else {}
    messages = values.get("messages", ())
    if not isinstance(messages, (list, tuple)):
        messages = ()

    for message in reversed(messages):
        if not isinstance(message, HumanMessage):
            continue
        content = message.content
        if not isinstance(content, str) or not content.strip():
            break
        try:
            user_message_id = uuid.UUID(str(message.id))
        except (TypeError, ValueError):
            break
        return ConciergeResumeInput(
            content=content,
            user_message_id=user_message_id,
            resume_value=resume_value,
        )

    raise ConciergeResumeInputError("Interrupted checkpoint has no resumable user message")


def latest_ag_ui_user_content(input_data: RunAgentInput) -> str:
    for message in reversed(input_data.messages):
        if isinstance(message, AGUIUserMessage):
            if not isinstance(message.content, str) or not message.content.strip():
                raise ValueError("The latest user message must contain text")
            return message.content.strip()

    raise ValueError("RunAgentInput must contain a user message")


def _checkpoint_thread_id(client_thread_id: str) -> str:
    return f"concierge:{client_thread_id}"


def _run_config(
    *,
    user_id: uuid.UUID,
    client_thread_id: str,
    run_id: str,
) -> RunnableConfig:
    return {
        "configurable": {
            "thread_id": _checkpoint_thread_id(client_thread_id),
        },
        "run_name": "travel-concierge-run",
        "tags": ["travel-concierge"],
        "metadata": {
            "user_id": str(user_id),
            "client_thread_id": client_thread_id,
            "run_id": run_id,
        },
        "recursion_limit": 25,
    }


def _latest_assistant_message(
    messages: Sequence[BaseMessage],
) -> AIMessage:
    for message in reversed(messages):
        if isinstance(message, AIMessage):
            return message

    raise RuntimeError("Concierge graph completed without an assistant message")


def _db_message_to_langchain(message: Message) -> BaseMessage:
    if message.role == "user":
        return HumanMessage(
            id=str(message.id),
            content=message.content,
        )

    if message.role == "assistant":
        return AIMessage(
            id=str(message.id),
            content=message.content,
        )

    raise ValueError(f"Unsupported message role: {message.role}")


def _concierge_failure_code(exc: Exception) -> str:
    if isinstance(exc, ModelCallLimitExceededError):
        return "agent_model_call_limit"

    if isinstance(exc, ToolCallLimitExceededError):
        return "agent_tool_call_limit"

    return failure_code(exc)


async def _load_db_snapshot_messages(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
):
    page = await list_messages(
        session,
        conversation_id=conversation_id,
        user_id=user_id,
        limit=settings.chat_context_max_messages,
    )

    messages = langchain_messages_to_agui(
        [_db_message_to_langchain(message) for message in page.items]
    )
    if len(messages) != len(page.items):
        raise RuntimeError("AG-UI snapshot conversion changed the message count")

    return [
        message.model_copy(
            update={
                "metadata": {
                    "conversationId": str(conversation_id),
                    "createdAt": db_message.created_at.isoformat(),
                    "status": db_message.status,
                    **(
                        {"artifact": db_message.artifact} if db_message.artifact is not None else {}
                    ),
                }
            }
        )
        for message, db_message in zip(messages, page.items, strict=True)
    ]


def _chunk_text(chunk: AIMessageChunk) -> str:
    text = chunk.text
    return str(text) if text else ""


def _serialize_tool_args(args: object) -> str:
    if isinstance(args, str):
        return args
    if args is None:
        return ""
    return json.dumps(
        args,
        ensure_ascii=False,
        separators=(",", ":"),
    )


def _tool_stream_events(
    message: BaseMessage,
    *,
    parent_message_id: str,
    open_tool_calls: set[str],
    tool_call_ids_by_index: dict[int, str],
) -> list[BaseEvent]:
    events: list[BaseEvent] = []

    if isinstance(message, ToolMessage):
        call_id = message.tool_call_id

        if call_id not in open_tool_calls:
            events.append(
                ToolCallStartEvent(
                    tool_call_id=call_id,
                    tool_call_name=message.name or "tool",
                    parent_message_id=parent_message_id,
                )
            )
            open_tool_calls.add(call_id)
        events.append(ToolCallEndEvent(tool_call_id=call_id))
        open_tool_calls.discard(call_id)
        events.append(
            ToolCallResultEvent(
                message_id=str(message.id or call_id),
                tool_call_id=call_id,
                content=_tool_result_text(message),
                role="tool",
                metadata={"status": message.status},
            )
        )
        return events

    if not isinstance(message, (AIMessage, AIMessageChunk)):
        return events

    tool_call_chunks = getattr(message, "tool_call_chunks", None) or ()

    if tool_call_chunks:
        for tool_call_chunk in tool_call_chunks:
            index = tool_call_chunk.get("index")
            chunk_id = tool_call_chunk.get("id")

            if isinstance(index, int) and isinstance(chunk_id, str) and chunk_id:
                tool_call_ids_by_index[index] = chunk_id

            if isinstance(chunk_id, str) and chunk_id:
                call_id: str | None = chunk_id
            elif isinstance(index, int):
                call_id = tool_call_ids_by_index.get(index)
            else:
                call_id = None

            name = tool_call_chunk.get("name")
            if (
                call_id is not None
                and isinstance(name, str)
                and name
                and call_id not in open_tool_calls
            ):
                events.append(
                    ToolCallStartEvent(
                        tool_call_id=call_id,
                        tool_call_name=name,
                        parent_message_id=parent_message_id,
                    )
                )
                open_tool_calls.add(call_id)

            args_delta = _serialize_tool_args(tool_call_chunk.get("args"))

            if call_id is not None and call_id in open_tool_calls and args_delta:
                events.append(
                    ToolCallArgsEvent(
                        tool_call_id=call_id,
                        delta=args_delta,
                    )
                )

        return events

    if isinstance(message, AIMessage):
        for tool_call in message.tool_calls:
            call_id = tool_call.get("id")

            if not isinstance(call_id, str) or not call_id:
                continue

            name = tool_call.get("name")

            if call_id not in open_tool_calls:
                events.append(
                    ToolCallStartEvent(
                        tool_call_id=call_id,
                        tool_call_name=(name if isinstance(name, str) and name else "tool"),
                        parent_message_id=parent_message_id,
                    )
                )
                open_tool_calls.add(call_id)

            args_delta = _serialize_tool_args(tool_call.get("args"))

            if args_delta:
                events.append(
                    ToolCallArgsEvent(
                        tool_call_id=call_id,
                        delta=args_delta,
                    )
                )

    return events


def _tool_result_text(message: ToolMessage) -> str:
    if message.status == "error":
        return "Tool execution failed."
    if isinstance(message.content, str):
        return message.content
    return json.dumps(
        message.content,
        ensure_ascii=False,
        default=str,
    )


async def _build_graph_input(
    graph: ConciergeGraph,
    *,
    config: RunnableConfig,
    prepared,
    current_message: HumanMessage,
) -> ConciergeState:
    snapshot = await graph.aget_state(config)
    values = snapshot.values or {}
    checkpoint_messages = values.get("messages", ())
    checkpoint_cursor = values.get("last_persisted_message_id")

    db_messages = prepared.history_messages
    db_cursor = str(db_messages[-1].id) if db_messages else None

    if db_cursor is None:
        aligned = checkpoint_cursor is None and not checkpoint_messages
    else:
        aligned = checkpoint_cursor == db_cursor and bool(checkpoint_messages)

    if aligned:
        return {"messages": [current_message]}

    history = [_db_message_to_langchain(message) for message in db_messages]

    return {
        "messages": [
            RemoveMessage(id=REMOVE_ALL_MESSAGES),
            *history,
            current_message,
        ],
        "last_persisted_message_id": db_cursor,
    }


async def stream_concierge_ag_ui(
    session: AsyncSession,
    graph: ConciergeGraph,
    *,
    conversation_id: uuid.UUID,
    user_id: uuid.UUID,
    input_data: RunAgentInput,
    chat_runtime: ChatRuntime,
    concierge_prepared_run: ActiveConciergeRun,
    places_provider: PlacesProvider | None = None,
    weather_provider: WeatherProvider | None = None,
    mcp_tools: Sequence[BaseTool] = (),
    resume_command: Command | None = None,
    run_control: RunControl | None = None,
) -> AsyncGenerator[BaseEvent, None]:
    chat_model = chat_runtime.model
    client_thread_id = input_data.thread_id
    run_id = input_data.run_id
    agent_run = concierge_prepared_run.agent_run
    prepared = concierge_prepared_run.prepared
    if run_control is not None:
        current_task = asyncio.current_task()
        if current_task is None:
            raise RuntimeError("Concierge stream requires an asyncio task")
        run_control.bind_task(current_task)
    content = (
        prepared.content if resume_command is not None else latest_ag_ui_user_content(input_data)
    )
    assistant_message_id = concierge_prepared_run.assistant_message_id
    user_message_id = concierge_prepared_run.user_message_id
    structured_output = structured_output_config(chat_runtime.provider)
    current_time = datetime.now(ZoneInfo(settings.app_timezone))
    trace = AgentRunTrace()
    planner_runner = LangGraphPlannerRunner(
        graph=get_concierge_planner_graph(),
        chat_model=chat_model,
        langchain_provider=chat_runtime.provider,
        current_time=current_time,
        timezone=settings.app_timezone,
        trace=trace,
        user_id=user_id,
        planner_settings=planner_settings,
        max_context_chars=settings.chat_context_max_chars,
        max_output_tokens=chat_runtime.max_output_tokens,
        max_total_tokens=settings.agent_max_total_tokens,
    )

    config = _run_config(user_id=user_id, client_thread_id=client_thread_id, run_id=run_id)
    context = ConciergeContext(
        chat_model=chat_model,
        user_id=user_id,
        assistant_message_id=assistant_message_id,
        current_time=datetime.now(ZoneInfo(settings.app_timezone)),
        timezone=settings.app_timezone,
        memory_extraction_enabled=True,
        structured_output_method=structured_output.method,
        structured_output_strict=structured_output.strict,
        tools=(
            *CONCIERGE_TOOLS,
            *mcp_tools,
        ),
        places_provider=places_provider,
        weather_provider=weather_provider,
        planner_runner=planner_runner,
        max_budget_conflict_resolutions=1,
    )

    stream_message_id = str(assistant_message_id)
    message_started = False
    text_emitted = False
    open_tool_calls: set[str] = set()
    tool_call_ids_by_index: dict[int, str] = {}
    assistant_text_parts: list[str] = []
    planning_step_started = False
    started = time.perf_counter()

    yield RunStartedEvent(
        thread_id=input_data.thread_id,
        run_id=input_data.run_id,
        input=input_data,
        metadata={"agentRunId": str(agent_run.id)},
    )

    try:
        if resume_command is not None:
            graph_input = resume_command
        else:
            current_message = HumanMessage(
                id=str(user_message_id),
                content=content,
            )
            graph_input = await _build_graph_input(
                graph,
                config=config,
                prepared=prepared,
                current_message=current_message,
            )

        async with asyncio.timeout(settings.agent_run_timeout):
            async for stream_mode, payload in graph.astream(
                input=graph_input,
                config=config,
                context=context,
                stream_mode=["messages", "updates", "custom"],
            ):
                if stream_mode == "custom":
                    if not isinstance(payload, Mapping):
                        continue
                    if payload.get("type") != "assistant_text_delta":
                        continue

                    delta = payload.get("delta")
                    if not isinstance(delta, str) or not delta:
                        continue
                    if not message_started:
                        yield TextMessageStartEvent(
                            message_id=stream_message_id,
                            role="assistant",
                        )
                        message_started = True

                    text_emitted = True
                    assistant_text_parts.append(delta)
                    yield TextMessageContentEvent(
                        message_id=stream_message_id,
                        delta=delta,
                    )
                    continue

                if stream_mode == "updates":
                    if not isinstance(payload, dict):
                        continue

                    for node_name, node_update in payload.items():
                        if not isinstance(node_update, dict):
                            continue

                        should_start = (
                            node_name == "analyze_turn" and node_update.get("route") == "plan"
                        )
                        if node_name == "resolve_budget_conflict":
                            resolution = node_update.get("budget_resolution")
                            should_start = (
                                isinstance(resolution, BudgetDecision)
                                and resolution.action != "cancel"
                            )

                        if should_start and not planning_step_started:
                            planning_step_started = True
                            yield StepStartedEvent(
                                step_name=PLANNER_STEP_NAME,
                                metadata={"label": PLANNER_STEP_LABEL},
                            )
                        elif node_name == "invoke_planner" and planning_step_started:
                            planning_step_started = False
                            yield StepFinishedEvent(
                                step_name=PLANNER_STEP_NAME,
                            )
                    continue

                if stream_mode != "messages":
                    continue

                chunk, metadata = payload
                if not _is_user_facing_stream_metadata(metadata):
                    continue

                if isinstance(chunk, BaseMessage):
                    for tool_event in _tool_stream_events(
                        chunk,
                        parent_message_id=stream_message_id,
                        open_tool_calls=open_tool_calls,
                        tool_call_ids_by_index=tool_call_ids_by_index,
                    ):
                        yield tool_event

                if not isinstance(chunk, AIMessageChunk):
                    continue
                delta = _chunk_text(chunk)
                if not delta:
                    continue

                if not message_started:
                    yield TextMessageStartEvent(
                        message_id=stream_message_id,
                        role="assistant",
                    )
                    message_started = True

                text_emitted = True
                assistant_text_parts.append(delta)
                yield TextMessageContentEvent(
                    message_id=stream_message_id,
                    delta=delta,
                )

        for call_id in tuple(open_tool_calls):
            open_tool_calls.discard(call_id)
            yield ToolCallEndEvent(tool_call_id=call_id)

        snapshot = await graph.aget_state(config)
        interrupts = tuple(
            getattr(snapshot, "interrupts", ()),
        )

        if interrupts:
            duration_ms = max(
                0,
                round((time.perf_counter() - started) * 1000),
            )
            await persist_interrupted_run_safely(
                session,
                agent_run_id=agent_run.id,
                trace=trace,
                duration_ms=duration_ms,
                estimated_cost_usd=None,
            )

            if message_started:
                yield TextMessageEndEvent(
                    message_id=stream_message_id,
                )

            yield build_interrupt_finish_event(
                thread_id=input_data.thread_id,
                run_id=input_data.run_id,
                interrupts=interrupts,
            )
            return

        values = snapshot.values or {}

        state_messages = [
            message for message in values.get("messages", ()) if isinstance(message, BaseMessage)
        ]

        graph_assistant = _latest_assistant_message(state_messages)
        assistant_text = str(graph_assistant.text)
        assistant_artifact: ItineraryPreviewArtifact | None = None
        planner_outcome = values.get("planner_outcome")
        if isinstance(planner_outcome, PlannerOutcome) and planner_outcome.plan is not None:
            request = planner_outcome.request
            assistant_artifact = await build_itinerary_preview(
                plan=planner_outcome.plan,
                destination=(
                    request.destination if request is not None else planner_outcome.plan.title
                ),
                travelers=request.travelers if request is not None else None,
                budget=request.budget if request is not None else None,
                warnings=planner_outcome.warnings,
                places_provider=places_provider,
                geocoding_tools=mcp_tools,
            )
        duration_ms = max(
            0,
            round((time.perf_counter() - started) * 1000),
        )
        if run_control is not None and not run_control.begin_finalization():
            raise asyncio.CancelledError

        _user_message, assistant_message = await persist_exchange(
            session,
            conversation_id=conversation_id,
            lease_token=prepared.lease_token,
            content=prepared.content,
            assistant_content=assistant_text,
            assistant_artifact=assistant_artifact,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
            agent_run_id=agent_run.id,
            trace=trace,
            duration_ms=duration_ms,
        )

        try:
            await graph.aupdate_state(
                config,
                {
                    "last_persisted_message_id": str(assistant_message.id),
                },
            )
        except Exception:
            logger.warning(
                "concierge_checkpoint.cursor_update_failed",
                extra={
                    "conversation_id": str(conversation_id),
                    "agent_run_id": str(agent_run.id),
                    "assistant_message_id": str(assistant_message.id),
                },
                exc_info=True,
            )

        # Some fake/non-streaming chat models emit no chunks. Fall back to the
        # final AI message so the protocol still produces a complete message.
        if not text_emitted:
            assistant_message = _latest_assistant_message(state_messages)
            fallback_text = str(assistant_message.text)
            yield TextMessageStartEvent(
                message_id=stream_message_id,
                role="assistant",
            )
            for start in range(0, len(fallback_text), FINAL_TEXT_CHUNK_SIZE):
                delta = fallback_text[start : start + FINAL_TEXT_CHUNK_SIZE]
                assistant_text_parts.append(delta)
                yield TextMessageContentEvent(
                    message_id=stream_message_id,
                    delta=delta,
                )
                if start + FINAL_TEXT_CHUNK_SIZE < len(fallback_text):
                    await asyncio.sleep(FINAL_TEXT_CHUNK_DELAY_SECONDS)

        yield TextMessageEndEvent(message_id=stream_message_id)

        try:
            snapshot_messages = await _load_db_snapshot_messages(
                session,
                user_id=user_id,
                conversation_id=conversation_id,
            )
        except Exception:
            snapshot_messages = None
            logger.exception(
                "concierge_snapshot.failed",
                extra={
                    "conversation_id": str(conversation_id),
                    "agent_run_id": str(agent_run.id),
                },
            )

        if snapshot_messages is not None:
            yield MessagesSnapshotEvent(
                messages=snapshot_messages,
                metadata={"source": "conversation-service"},
            )

        yield RunFinishedEvent(
            thread_id=input_data.thread_id,
            run_id=input_data.run_id,
            result={"agentRunId": str(agent_run.id)},
        )

    except asyncio.CancelledError:
        duration_ms = max(
            0,
            round((time.perf_counter() - started) * 1000),
        )
        cancel_reason = run_control.claim_cancellation() if run_control is not None else None
        if cancel_reason == "user_stop":
            await persist_cancelled_exchange(
                session,
                conversation_id=conversation_id,
                lease_token=prepared.lease_token,
                content=prepared.content,
                partial_assistant_content="".join(assistant_text_parts),
                user_message_id=user_message_id,
                assistant_message_id=assistant_message_id,
                agent_run_id=agent_run.id,
                trace=trace,
                duration_ms=duration_ms,
                estimated_cost_usd=None,
            )
            for call_id in tuple(open_tool_calls):
                open_tool_calls.discard(call_id)
                yield ToolCallEndEvent(tool_call_id=call_id)
            if message_started:
                yield TextMessageEndEvent(message_id=stream_message_id)

            snapshot_messages = await _load_db_snapshot_messages(
                session,
                user_id=user_id,
                conversation_id=conversation_id,
            )
            yield MessagesSnapshotEvent(
                messages=snapshot_messages,
                metadata={"source": "conversation-service"},
            )
            yield RunFinishedEvent(
                thread_id=input_data.thread_id,
                run_id=input_data.run_id,
                outcome=RunFinishedCancelledOutcome(type="cancelled"),
                result={"agentRunId": str(agent_run.id)},
            )
            return

        # Release the conversation first so an immediate retry does not race
        # the cancelled run's trace persistence.
        await release_conversation_lease_safely(
            session,
            conversation_id=conversation_id,
            lease_token=prepared.lease_token,
        )
        await persist_cancelled_run_safely(
            session,
            agent_run_id=agent_run.id,
            trace=trace,
            duration_ms=duration_ms,
            estimated_cost_usd=None,
        )
        raise

    except TimeoutError:
        duration_ms = max(
            0,
            round((time.perf_counter() - started) * 1000),
        )
        await persist_failed_run_safely(
            session,
            agent_run_id=agent_run.id,
            failure_code_value="agent_timeout",
            trace=trace,
            duration_ms=duration_ms,
            estimated_cost_usd=None,
        )
        logger.warning(
            "concierge_run.timeout",
            extra={
                "run_id": input_data.run_id,
                "conversation_id": str(conversation_id),
                "agent_run_id": str(agent_run.id),
                "duration_ms": duration_ms,
            },
        )

        for call_id in tuple(open_tool_calls):
            open_tool_calls.discard(call_id)
            yield ToolCallEndEvent(tool_call_id=call_id)

        if message_started:
            yield TextMessageEndEvent(message_id=stream_message_id)
        yield RunErrorEvent(
            code="concierge_timeout",
            message="The concierge request timed out.",
        )

    except Exception as exc:
        duration_ms = max(
            0,
            round((time.perf_counter() - started) * 1000),
        )

        await persist_failed_run_safely(
            session,
            agent_run_id=agent_run.id,
            failure_code_value=_concierge_failure_code(exc),
            trace=trace,
            duration_ms=duration_ms,
            estimated_cost_usd=None,
        )

        logger.exception(
            "concierge_run.failed",
            extra={
                "run_id": input_data.run_id,
                "conversation_id": str(conversation_id),
                "agent_run_id": str(agent_run.id),
                "user_id": str(user_id),
                "error_type": type(exc).__name__,
            },
        )
        for call_id in tuple(open_tool_calls):
            open_tool_calls.discard(call_id)
            yield ToolCallEndEvent(tool_call_id=call_id)

        if message_started:
            yield TextMessageEndEvent(message_id=stream_message_id)

        yield RunErrorEvent(
            code="concierge_run_failed",
            message="The concierge could not complete this request.",
        )
    finally:
        await release_conversation_lease_safely(
            session,
            conversation_id=conversation_id,
            lease_token=prepared.lease_token,
        )
        if run_control is not None:
            run_control.mark_terminal()

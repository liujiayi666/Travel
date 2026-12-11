import asyncio
import logging
import time
import uuid
from collections.abc import AsyncGenerator, Sequence

from ag_ui.core import (
    BaseEvent,
    MessagesSnapshotEvent,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedEvent,
    RunStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
)
from ag_ui.core import UserMessage as AGUIUserMessage
from ag_ui_langgraph.utils import langchain_messages_to_agui
from langchain_core.messages import (
    AIMessage,
    AIMessageChunk,
    BaseMessage,
    HumanMessage,
    RemoveMessage,
)
from langchain_core.runnables import RunnableConfig
from langgraph.graph.message import REMOVE_ALL_MESSAGES
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.trace import AgentRunTrace
from app.concierge.context import ConciergeContext
from app.concierge.service import ActiveConciergeRun
from app.concierge.state import ConciergeState
from app.concierge.tools import CONCIERGE_TOOLS
from app.conversations.models import Message
from app.conversations.service import (
    failure_code,
    list_messages,
    persist_cancelled_run_safely,
    persist_exchange,
    persist_failed_run_safely,
    release_conversation_lease_safely,
)
from app.core.config import settings
from app.llm_langchain.factory import ChatRuntime, structured_output_config

logger = logging.getLogger(__name__)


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


ConciergeGraph = CompiledStateGraph[
    ConciergeState,  # state
    ConciergeContext,
    ConciergeState,  # input
    ConciergeState,  # output
]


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

    return langchain_messages_to_agui([_db_message_to_langchain(message) for message in page.items])


def _chunk_text(chunk: AIMessageChunk) -> str:
    text = chunk.text
    return str(text) if text else ""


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
) -> AsyncGenerator[BaseEvent, None]:
    content = latest_ag_ui_user_content(input_data)
    chat_model = chat_runtime.model
    client_thread_id = input_data.thread_id
    run_id = input_data.run_id
    agent_run = concierge_prepared_run.agent_run
    prepared = concierge_prepared_run.prepared
    assistant_message_id = concierge_prepared_run.assistant_message_id
    user_message_id = concierge_prepared_run.user_message_id
    structured_output = structured_output_config(chat_runtime.provider)

    config = _run_config(user_id=user_id, client_thread_id=client_thread_id, run_id=run_id)
    context = ConciergeContext(
        chat_model=chat_model,
        user_id=user_id,
        assistant_message_id=assistant_message_id,
        memory_extraction_enabled=True,
        structured_output_method=structured_output.method,
        structured_output_strict=structured_output.strict,
        tools=CONCIERGE_TOOLS,
    )

    stream_message_id = str(assistant_message_id)
    message_started = False
    text_emitted = False
    trace = AgentRunTrace()
    started = time.perf_counter()

    yield RunStartedEvent(
        thread_id=input_data.thread_id,
        run_id=input_data.run_id,
        input=input_data,
        metadata={"agentRunId": str(agent_run.id)},
    )

    current_message = HumanMessage(
        id=str(user_message_id),
        content=content,
    )

    try:
        graph_input = await _build_graph_input(
            graph,
            config=config,
            prepared=prepared,
            current_message=current_message,
        )

        async with asyncio.timeout(settings.agent_run_timeout):
            async for chunk, _metadata in graph.astream(
                input=graph_input,
                config=config,
                context=context,
                stream_mode="messages",
            ):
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
                yield TextMessageContentEvent(
                    message_id=stream_message_id,
                    delta=delta,
                )

        snapshot = await graph.aget_state(config)
        values = snapshot.values or {}

        state_messages = [
            message for message in values.get("messages", ()) if isinstance(message, BaseMessage)
        ]

        graph_assistant = _latest_assistant_message(state_messages)
        assistant_text = str(graph_assistant.text)
        duration_ms = max(
            0,
            round((time.perf_counter() - started) * 1000),
        )

        _user_message, assistant_message = await persist_exchange(
            session,
            conversation_id=conversation_id,
            lease_token=prepared.lease_token,
            content=prepared.content,
            assistant_content=assistant_text,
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
            yield TextMessageStartEvent(
                message_id=stream_message_id,
                role="assistant",
            )
            yield TextMessageContentEvent(
                message_id=stream_message_id,
                delta=str(assistant_message.text),
            )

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
            yield MessagesSnapshotEvent(messages=snapshot_messages)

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
            failure_code_value=failure_code(exc),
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

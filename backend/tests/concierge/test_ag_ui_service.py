import asyncio
import uuid
from collections.abc import Sequence
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any, cast

import pytest
from ag_ui.core import (
    EventType,
    MessagesSnapshotEvent,
    RunAgentInput,
    RunErrorEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
    UserMessage,
)
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import select

from app.agent.models import AgentRun
from app.concierge.ag_ui_service import (
    ConciergeGraph,
    latest_ag_ui_user_content,
    stream_concierge_ag_ui,
)
from app.concierge.graph import build_concierge_graph
from app.concierge.service import prepare_concierge_run
from app.conversations.models import Conversation, Message
from app.core.config import settings
from app.llm_langchain.factory import ChatRuntime
from tests.concierge.conftest import ConciergeTestDatabase
from tests.concierge.support import FakeConciergeGraph
from tests.concierge.test_graph import RecordingChatModel


def make_input(
    *,
    thread_id: str = "client-thread",
    messages: Sequence[UserMessage] | None = None,
) -> RunAgentInput:
    return RunAgentInput(
        thread_id=thread_id,
        run_id="run-1",
        messages=list(messages or [UserMessage(id="user-1", content="推荐一个日本目的地。")]),
    )


def make_chat_runtime(model) -> ChatRuntime:
    return cast(
        ChatRuntime,
        SimpleNamespace(
            provider="deepseek",
            model=model,
            max_output_tokens=8192,
        ),
    )


class HangingConciergeGraph:
    async def aget_state(self, config: RunnableConfig):
        del config
        return SimpleNamespace(values={})

    async def astream(self, *args, **kwargs):
        del args, kwargs
        while True:
            await asyncio.sleep(0.01)
            yield AIMessageChunk(content=""), {}


async def prepare_active(
    database: ConciergeTestDatabase,
    *,
    content: str = "推荐一个日本目的地。",
):
    async with database.session_factory() as session:
        active = await prepare_concierge_run(
            session,
            user_id=database.user_id,
            conversation_id=database.conversation_id,
            content=content,
            provider_name="deepseek",
            model="recording-chat-model",
        )
        return session, active


def test_latest_ag_ui_user_content_uses_latest_trimmed_message() -> None:
    payload = make_input(
        messages=[
            UserMessage(id="user-1", content="旧问题"),
            UserMessage(id="user-2", content="  最新问题  "),
        ]
    )

    assert latest_ag_ui_user_content(payload) == "最新问题"


def test_latest_ag_ui_user_content_rejects_blank_message() -> None:
    payload = make_input(
        messages=[UserMessage(id="user-1", content="   ")],
    )

    with pytest.raises(ValueError, match="must contain text"):
        latest_ag_ui_user_content(payload)


@pytest.mark.anyio
async def test_stream_persists_exchange_completes_run_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph()
    model = RecordingChatModel()
    session, active = await prepare_active(concierge_db)
    input_data = make_input(thread_id=str(concierge_db.conversation_id))

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=input_data,
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message)
                    .where(Message.conversation_id == concierge_db.conversation_id)
                    .order_by(Message.created_at.asc(), Message.id.asc())
                )
            ).all()
        )

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.TEXT_MESSAGE_START,
        EventType.TEXT_MESSAGE_CONTENT,
        EventType.TEXT_MESSAGE_CONTENT,
        EventType.TEXT_MESSAGE_END,
        EventType.MESSAGES_SNAPSHOT,
        EventType.RUN_FINISHED,
    ]
    assert agent_run is not None
    assert agent_run.status == "completed"
    assert agent_run.user_message_id == messages[0].id
    assert agent_run.assistant_message_id == messages[1].id
    assert conversation is not None
    assert conversation.processing_token is None
    assert [message.role for message in messages] == ["user", "assistant"]

    text_start_event = events[1]
    assert isinstance(text_start_event, TextMessageStartEvent)
    assert text_start_event.message_id == str(messages[1].id)

    snapshot_event = events[5]
    assert isinstance(snapshot_event, MessagesSnapshotEvent)
    assert [message.id for message in snapshot_event.messages] == [
        str(messages[0].id),
        str(messages[1].id),
    ]


@pytest.mark.anyio
async def test_stream_failure_marks_run_failed_without_messages(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(error=RuntimeError("private provider response"))
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert agent_run is not None
    assert agent_run.status == "failed"
    assert conversation is not None
    assert conversation.processing_token is None
    assert messages == []

    error_event = events[-1]
    assert isinstance(error_event, RunErrorEvent)
    assert error_event.code == "concierge_run_failed"
    assert "private provider response" not in error_event.message


@pytest.mark.anyio
async def test_stream_cancellation_marks_run_cancelled_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(error=asyncio.CancelledError())
    session, active = await prepare_active(concierge_db)
    events = []

    with pytest.raises(asyncio.CancelledError):
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        ):
            events.append(event)
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert [event.type for event in events] == [EventType.RUN_STARTED]
    assert agent_run is not None
    assert agent_run.status == "cancelled"
    assert conversation is not None
    assert conversation.processing_token is None
    assert messages == []


@pytest.mark.anyio
async def test_stream_falls_back_to_final_message_once(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(chunks=())
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    assert sum(isinstance(event, TextMessageStartEvent) for event in events) == 1
    assert sum(isinstance(event, TextMessageEndEvent) for event in events) == 1
    assert (
        "".join(event.delta for event in events if isinstance(event, TextMessageContentEvent))
        == "推荐九州，适合自然风光。"
    )


@pytest.mark.anyio
async def test_real_graph_streams_through_ag_ui(
    concierge_db: ConciergeTestDatabase,
) -> None:
    class ToolBindableGenericFakeChatModel(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs: Any) -> Any:
            del tools, kwargs
            return self

    model = ToolBindableGenericFakeChatModel(
        messages=iter([AIMessage(content="推荐九州。")]),
    )
    graph = build_concierge_graph(checkpointer=InMemorySaver())
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            graph,
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    text = "".join(event.delta for event in events if isinstance(event, TextMessageContentEvent))
    assert text == "推荐九州。"


@pytest.mark.anyio
async def test_stale_checkpoint_is_rebuilt_from_database_before_run(
    concierge_db: ConciergeTestDatabase,
) -> None:
    old_user_id = uuid.uuid4()
    old_assistant_id = uuid.uuid4()
    created_at = datetime.now(UTC)

    async with concierge_db.session_factory() as session:
        session.add_all(
            [
                Message(
                    id=old_user_id,
                    conversation_id=concierge_db.conversation_id,
                    role="user",
                    content="我上次说过喜欢自然风光。",
                    created_at=created_at,
                ),
                Message(
                    id=old_assistant_id,
                    conversation_id=concierge_db.conversation_id,
                    role="assistant",
                    content="记住了，你更喜欢自然风光。",
                    created_at=created_at + timedelta(microseconds=1),
                ),
            ]
        )
        await session.commit()

    model = RecordingChatModel()
    graph = build_concierge_graph(checkpointer=InMemorySaver())
    config: RunnableConfig = {
        "configurable": {
            "thread_id": f"concierge:{concierge_db.conversation_id}",
        }
    }
    await graph.aupdate_state(
        config,
        {
            "messages": [
                HumanMessage(id="stale-user", content="这是错误的旧上下文。"),
            ],
            "last_persisted_message_id": "stale-user",
        },
    )

    session, active = await prepare_active(concierge_db)
    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            graph,
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(model),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    checkpoint = await graph.aget_state(config)
    checkpoint_values = checkpoint.values or {}
    checkpoint_messages = checkpoint_values["messages"]

    async with concierge_db.session_factory() as verify_session:
        db_messages = list(
            (
                await verify_session.scalars(
                    select(Message)
                    .where(Message.conversation_id == concierge_db.conversation_id)
                    .order_by(Message.created_at.asc(), Message.id.asc())
                )
            ).all()
        )

    assert [message.id for message in checkpoint_messages] == [
        str(message.id) for message in db_messages
    ]
    assert checkpoint_values["last_persisted_message_id"] == str(db_messages[-1].id)
    assert "这是错误的旧上下文。" not in str(
        [message.content for message in model.seen_messages[-1]]
    )
    assert any(
        "我上次说过喜欢自然风光。" in str(message.content) for message in model.seen_messages[-1]
    )
    assert events[-1].type == EventType.RUN_FINISHED


@pytest.mark.anyio
async def test_checkpoint_read_failure_fails_run_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph(
        state_error=RuntimeError("checkpoint unavailable"),
    )
    session, active = await prepare_active(concierge_db)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.RUN_ERROR,
    ]
    assert agent_run is not None
    assert agent_run.status == "failed"
    assert conversation is not None
    assert conversation.processing_token is None


@pytest.mark.anyio
async def test_snapshot_failure_after_commit_keeps_run_successful(
    concierge_db: ConciergeTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    graph = FakeConciergeGraph()
    session, active = await prepare_active(concierge_db)

    async def fail_snapshot(*args, **kwargs):
        del args, kwargs
        raise RuntimeError("snapshot query failed")

    monkeypatch.setattr(
        "app.concierge.ag_ui_service._load_db_snapshot_messages",
        fail_snapshot,
    )

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, graph),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)
        messages = list(
            (
                await verify_session.scalars(
                    select(Message).where(Message.conversation_id == concierge_db.conversation_id)
                )
            ).all()
        )

    assert events[-1].type == EventType.RUN_FINISHED
    assert all(event.type != EventType.RUN_ERROR for event in events)
    assert all(event.type != EventType.MESSAGES_SNAPSHOT for event in events)
    assert agent_run is not None
    assert agent_run.status == "completed"
    assert conversation is not None
    assert conversation.processing_token is None
    assert [message.role for message in messages] == ["user", "assistant"]


@pytest.mark.anyio
async def test_concierge_timeout_marks_run_failed_and_releases_lease(
    concierge_db: ConciergeTestDatabase,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    session, active = await prepare_active(
        concierge_db,
        content="这条请求会一直挂起。",
    )
    monkeypatch.setattr(settings, "agent_run_timeout", 0.05)

    events = [
        event
        async for event in stream_concierge_ag_ui(
            session,
            cast(ConciergeGraph, HangingConciergeGraph()),
            conversation_id=concierge_db.conversation_id,
            user_id=concierge_db.user_id,
            input_data=make_input(thread_id=str(concierge_db.conversation_id)),
            chat_runtime=make_chat_runtime(RecordingChatModel()),
            concierge_prepared_run=active,
        )
    ]
    await session.close()

    async with concierge_db.session_factory() as verify_session:
        agent_run = await verify_session.get(AgentRun, active.agent_run.id)
        conversation = await verify_session.get(Conversation, concierge_db.conversation_id)

    assert [event.type for event in events] == [
        EventType.RUN_STARTED,
        EventType.RUN_ERROR,
    ]
    error_event = events[-1]
    assert isinstance(error_event, RunErrorEvent)
    assert error_event.code == "concierge_timeout"
    assert agent_run is not None
    assert agent_run.status == "failed"
    assert agent_run.failure_code == "agent_timeout"
    assert conversation is not None
    assert conversation.processing_token is None

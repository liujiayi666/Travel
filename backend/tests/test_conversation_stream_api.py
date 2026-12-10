import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any, cast
from unittest.mock import AsyncMock

import pytest
from ag_ui.core import RunAgentInput, RunStartedEvent
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.agent.models import AgentRun
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.conversations.ag_ui_service import stream_planner_ag_ui
from app.conversations.models import Conversation, Message
from app.conversations.service import prepare_conversation_run
from app.core.config import settings
from app.core.db import get_db
from app.llm_langchain.dependencies import get_chat_runtime
from app.llm_langchain.errors import LangChainProviderError
from app.llm_langchain.factory import ChatRuntime
from app.main import create_app
from app.planner.models import RequirementGateResult
from app.planner.streaming import cancel_on_close


def completed_state(message: str) -> dict[str, object]:
    return {
        "is_travel_planning": True,
        "final_message": message,
        "requirements": RequirementGateResult(
            request=None,
            assumptions=(),
            warnings=(),
            issues=(),
            clarification_question=None,
            status="request_ready",
        ),
        "plan_issues": (),
        "plan": None,
        "history": (),
    }


class FakePlannerGraph:
    def __init__(
        self,
        *,
        state: dict[str, object] | None = None,
        error: Exception | None = None,
    ) -> None:
        self.ainvoke = AsyncMock(return_value=state, side_effect=error)
        self.aget_state = AsyncMock(return_value=SimpleNamespace(values={}))
        self.aupdate_state = AsyncMock()


class BlockingPlannerGraph:
    def __init__(self) -> None:
        self.entered = asyncio.Event()
        self.aupdate_state = AsyncMock()

    async def aget_state(self, *args: Any, **kwargs: Any) -> SimpleNamespace:
        del args, kwargs
        self.entered.set()
        return SimpleNamespace(values={})

    async def ainvoke(self, *args: Any, **kwargs: Any) -> dict[str, object]:
        del args, kwargs
        await asyncio.Event().wait()
        return {}


class FakePlannerChatModel:
    model_name = "test-model"

    def with_structured_output(self, schema, **kwargs):
        del schema, kwargs


class FakeChatRuntime:
    provider = "deepseek"
    model = FakePlannerChatModel()
    max_output_tokens = 8192


@pytest.fixture
async def session_factory() -> AsyncIterator[async_sessionmaker[AsyncSession]]:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
        autoflush=False,
    )

    try:
        yield factory
    finally:
        async with factory() as session:
            await session.execute(
                delete(User).where(User.email.like("conversation-stream-test-%@example.com"))
            )
            await session.commit()
        await engine.dispose()


async def persist_conversation(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    email_prefix: str = "conversation-stream-test",
) -> tuple[uuid.UUID, uuid.UUID]:
    async with session_factory() as session:
        user = User(
            email=f"{email_prefix}-{uuid.uuid4().hex}@example.com",
            password_hash="unused-test-hash",
            display_name="Stream",
        )
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="Stream")
        session.add(conversation)
        await session.commit()
    return user.id, conversation.id


@asynccontextmanager
async def make_client(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: uuid.UUID,
    graph: FakePlannerGraph,
) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)
    app.dependency_overrides[get_chat_runtime] = FakeChatRuntime
    app.state.travel_planner_graph = graph

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client

    app.dependency_overrides.clear()


def stream_payload(*, thread_id: uuid.UUID, run_id: str, content: str = "杭州两天") -> dict:
    return {
        "threadId": str(thread_id),
        "runId": run_id,
        "messages": [
            {
                "id": str(uuid.uuid4()),
                "role": "user",
                "content": content,
            }
        ],
        "tools": [],
        "context": [],
        "state": {},
        "forwardedProps": {},
    }


@pytest.mark.anyio
async def test_stream_persists_exchange_and_emits_ag_ui_snapshot(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, conversation_id = await persist_conversation(session_factory)
    graph = FakePlannerGraph(state=completed_state("杭州两天行程"))

    async with make_client(session_factory, user_id=user_id, graph=graph) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages/stream",
            json=stream_payload(
                thread_id=conversation_id,
                run_id=str(uuid.uuid4()),
            ),
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    assert '"type":"RUN_STARTED"' in response.text
    assert '"type":"TEXT_MESSAGE_CONTENT"' in response.text
    assert '"type":"MESSAGES_SNAPSHOT"' in response.text
    assert '"source":"conversation-service"' in response.text
    assert '"type":"RUN_FINISHED"' in response.text
    graph.ainvoke.assert_awaited_once()

    async with session_factory() as session:
        messages = list(
            (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation_id)
                    .order_by(Message.created_at.asc())
                )
            ).all()
        )
        run = await session.scalar(
            select(AgentRun).where(AgentRun.conversation_id == conversation_id)
        )
        conversation = await session.scalar(
            select(Conversation).where(Conversation.id == conversation_id)
        )

    assert [message.content for message in messages] == ["杭州两天", "杭州两天行程"]
    assert run is not None
    assert run.status == "completed"
    assert conversation is not None
    assert conversation.processing_token is None


@pytest.mark.anyio
async def test_stream_failure_emits_run_error_without_partial_messages(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, conversation_id = await persist_conversation(session_factory)
    graph = FakePlannerGraph(error=LangChainProviderError("provider failed"))

    async with make_client(session_factory, user_id=user_id, graph=graph) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages/stream",
            json=stream_payload(
                thread_id=conversation_id,
                run_id=str(uuid.uuid4()),
            ),
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    assert '"type":"RUN_ERROR"' in response.text

    async with session_factory() as session:
        messages = list(
            (
                await session.scalars(
                    select(Message).where(Message.conversation_id == conversation_id)
                )
            ).all()
        )
        run = await session.scalar(
            select(AgentRun).where(AgentRun.conversation_id == conversation_id)
        )
        conversation = await session.scalar(
            select(Conversation).where(Conversation.id == conversation_id)
        )

    assert messages == []
    assert run is not None
    assert run.status == "failed"
    assert conversation is not None
    assert conversation.processing_token is None


@pytest.mark.anyio
async def test_stream_rejects_thread_mismatch_before_graph_start(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, conversation_id = await persist_conversation(session_factory)
    graph = FakePlannerGraph(state=completed_state("unused"))

    async with make_client(session_factory, user_id=user_id, graph=graph) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages/stream",
            json=stream_payload(
                thread_id=uuid.uuid4(),
                run_id=str(uuid.uuid4()),
            ),
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 422
    graph.ainvoke.assert_not_awaited()


@pytest.mark.anyio
async def test_stream_hides_foreign_conversation_before_graph_start(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    _, conversation_id = await persist_conversation(session_factory)
    attacker_id, _ = await persist_conversation(session_factory, email_prefix="stream-attacker")
    graph = FakePlannerGraph(state=completed_state("unused"))

    async with make_client(
        session_factory,
        user_id=attacker_id,
        graph=graph,
    ) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation_id}/messages/stream",
            json=stream_payload(
                thread_id=conversation_id,
                run_id=str(uuid.uuid4()),
            ),
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 404
    graph.ainvoke.assert_not_awaited()


@pytest.mark.anyio
async def test_closing_stream_cancels_run_and_releases_lease(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    user_id, conversation_id = await persist_conversation(session_factory)

    async with session_factory() as session:
        prepared = await prepare_conversation_run(
            session,
            user_id=user_id,
            conversation_id=conversation_id,
            content="杭州两天",
        )
        graph = BlockingPlannerGraph()
        events = cancel_on_close(
            stream_planner_ag_ui(
                session,
                chat_runtime=cast(ChatRuntime, FakeChatRuntime()),
                prepared=prepared,
                graph=graph,
                protocol_run_id=str(uuid.uuid4()),
            )
        )
        first = await anext(events)
        assert isinstance(first, RunStartedEvent)
        await graph.entered.wait()
        await events.aclose()

    async with session_factory() as session:
        run = await session.scalar(
            select(AgentRun).where(AgentRun.conversation_id == conversation_id)
        )
        conversation = await session.scalar(
            select(Conversation).where(Conversation.id == conversation_id)
        )

    assert prepared.lease_token is not None
    assert run is not None
    assert run.status == "cancelled"
    assert conversation is not None
    assert conversation.processing_token is None


def test_stream_payload_parses_as_run_agent_input() -> None:
    conversation_id = uuid.uuid4()
    parsed = RunAgentInput.model_validate(
        stream_payload(thread_id=conversation_id, run_id=str(uuid.uuid4()))
    )

    assert parsed.thread_id == str(conversation_id)

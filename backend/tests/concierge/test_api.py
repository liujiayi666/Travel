import json
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.models import AgentRun
from app.auth.dependencies import get_current_user
from app.concierge.dependencies import require_owned_conversation
from app.concierge.service import prepare_concierge_run
from app.conversations.models import Message
from app.conversations.service import release_conversation_lease_safely
from app.core.config import settings
from app.core.db import get_db
from app.llm_langchain.dependencies import get_chat_runtime
from app.main import create_app
from tests.concierge.conftest import ConciergeTestDatabase
from tests.concierge.support import FakeConciergeGraph
from tests.concierge.test_graph import RecordingChatModel


def parse_sse_events(body: str) -> list[dict[str, object]]:
    events: list[dict[str, object]] = []
    for frame in body.split("\n\n"):
        data_lines = [
            line.removeprefix("data:").strip()
            for line in frame.splitlines()
            if line.startswith("data:")
        ]
        if data_lines:
            events.append(json.loads("\n".join(data_lines)))
    return events


@asynccontextmanager
async def make_client(
    database: ConciergeTestDatabase,
    *,
    graph: FakeConciergeGraph | None,
) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with database.session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=database.user_id)
    app.dependency_overrides[require_owned_conversation] = lambda: None
    app.dependency_overrides[get_chat_runtime] = lambda: SimpleNamespace(
        provider="deepseek",
        model=RecordingChatModel(),
        max_output_tokens=8192,
    )
    app.state.concierge_graph = graph

    try:
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://test",
        ) as client:
            yield client
    finally:
        app.dependency_overrides.clear()


@pytest.mark.anyio
async def test_concierge_api_streams_and_persists_exchange(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph()

    async with make_client(concierge_db, graph=graph) as client:
        response = await client.post(
            f"/api/v1/concierge/conversations/{concierge_db.conversation_id}/agent",
            headers={"origin": settings.frontend_origin},
            json={
                "threadId": str(concierge_db.conversation_id),
                "runId": "run-1",
                "messages": [
                    {
                        "id": "user-1",
                        "role": "user",
                        "content": "推荐一个日本目的地。",
                    }
                ],
            },
        )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    events = parse_sse_events(response.text)
    assert [event["type"] for event in events] == [
        "RUN_STARTED",
        "TEXT_MESSAGE_START",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_CONTENT",
        "TEXT_MESSAGE_END",
        "MESSAGES_SNAPSHOT",
        "RUN_FINISHED",
    ]
    assert events[-1]["threadId"] == str(concierge_db.conversation_id)

    async with concierge_db.session_factory() as session:
        agent_run = await session.scalar(
            select(AgentRun).where(AgentRun.conversation_id == concierge_db.conversation_id)
        )
        messages = list(
            (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == concierge_db.conversation_id)
                    .order_by(Message.created_at.asc(), Message.id.asc())
                )
            ).all()
        )

    assert agent_run is not None
    assert agent_run.status == "completed"
    assert [message.role for message in messages] == ["user", "assistant"]
    text_start_event = next(event for event in events if event["type"] == "TEXT_MESSAGE_START")
    assert text_start_event["messageId"] == str(messages[1].id)


@pytest.mark.anyio
async def test_concierge_api_returns_503_when_graph_is_not_configured(
    concierge_db: ConciergeTestDatabase,
) -> None:
    async with make_client(concierge_db, graph=None) as client:
        response = await client.post(
            f"/api/v1/concierge/conversations/{concierge_db.conversation_id}/agent",
            headers={"origin": settings.frontend_origin},
            json={
                "threadId": str(concierge_db.conversation_id),
                "runId": "run-1",
                "messages": [
                    {
                        "id": "user-1",
                        "role": "user",
                        "content": "推荐一个日本目的地。",
                    }
                ],
            },
        )

    assert response.status_code == 503


@pytest.mark.anyio
async def test_concierge_api_rejects_mismatched_thread_id(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph()

    async with make_client(concierge_db, graph=graph) as client:
        response = await client.post(
            f"/api/v1/concierge/conversations/{concierge_db.conversation_id}/agent",
            headers={"origin": settings.frontend_origin},
            json={
                "threadId": str(uuid.uuid4()),
                "runId": "run-1",
                "messages": [
                    {
                        "id": "user-1",
                        "role": "user",
                        "content": "推荐一个日本目的地。",
                    }
                ],
            },
        )

    assert response.status_code == 422
    assert graph.inputs == []


@pytest.mark.anyio
async def test_concierge_api_rejects_blank_run_id(
    concierge_db: ConciergeTestDatabase,
) -> None:
    async with make_client(concierge_db, graph=FakeConciergeGraph()) as client:
        response = await client.post(
            f"/api/v1/concierge/conversations/{concierge_db.conversation_id}/agent",
            headers={"origin": settings.frontend_origin},
            json={
                "threadId": str(concierge_db.conversation_id),
                "runId": "   ",
                "messages": [
                    {
                        "id": "user-1",
                        "role": "user",
                        "content": "推荐一个日本目的地。",
                    }
                ],
            },
        )

    assert response.status_code == 422


@pytest.mark.anyio
async def test_concierge_api_returns_409_when_conversation_is_leased(
    concierge_db: ConciergeTestDatabase,
) -> None:
    graph = FakeConciergeGraph()

    async with concierge_db.session_factory() as session:
        active = await prepare_concierge_run(
            session,
            user_id=concierge_db.user_id,
            conversation_id=concierge_db.conversation_id,
            content="第一个请求",
            provider_name="deepseek",
            model="recording-chat-model",
        )

    try:
        async with make_client(concierge_db, graph=graph) as client:
            response = await client.post(
                f"/api/v1/concierge/conversations/{concierge_db.conversation_id}/agent",
                headers={"origin": settings.frontend_origin},
                json={
                    "threadId": str(concierge_db.conversation_id),
                    "runId": "run-2",
                    "messages": [
                        {
                            "id": "user-2",
                            "role": "user",
                            "content": "第二个请求",
                        }
                    ],
                },
            )
    finally:
        async with concierge_db.session_factory() as session:
            await release_conversation_lease_safely(
                session,
                conversation_id=concierge_db.conversation_id,
                lease_token=active.prepared.lease_token,
            )

    assert response.status_code == 409
    assert graph.inputs == []


@pytest.mark.anyio
async def test_preparing_new_run_expires_stale_running_agent_run(
    concierge_db: ConciergeTestDatabase,
) -> None:
    stale_run_id = uuid.uuid4()
    started_at = datetime.now(UTC) - timedelta(seconds=settings.agent_run_timeout + 1)

    async with concierge_db.session_factory() as session:
        stale_run = AgentRun(
            id=stale_run_id,
            user_id=concierge_db.user_id,
            conversation_id=concierge_db.conversation_id,
            provider_name="deepseek",
            model="recording-chat-model",
            status="running",
            started_at=started_at,
            step_count=0,
            input_tokens=0,
            output_tokens=0,
        )
        session.add(stale_run)
        await session.commit()

    async with concierge_db.session_factory() as session:
        active = await prepare_concierge_run(
            session,
            user_id=concierge_db.user_id,
            conversation_id=concierge_db.conversation_id,
            content="新请求",
            provider_name="deepseek",
            model="recording-chat-model",
        )

    try:
        async with concierge_db.session_factory() as session:
            stale_run = await session.get(AgentRun, stale_run_id)

        assert stale_run is not None
        assert stale_run.status == "failed"
        assert stale_run.failure_code == "run_interrupted"
        assert stale_run.finished_at is not None
    finally:
        async with concierge_db.session_factory() as session:
            await release_conversation_lease_safely(
                session,
                conversation_id=concierge_db.conversation_id,
                lease_token=active.prepared.lease_token,
            )

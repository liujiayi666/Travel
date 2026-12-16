import asyncio
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.agents.models import AgentRun
from app.agents.run_registry import RunControl
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.conversations.models import Conversation, Message
from app.core.config import settings
from app.core.db import get_db
from app.main import create_app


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
                delete(User).where(User.email.like("conversation-api-test-%@example.com"))
            )
            await session.commit()
        await engine.dispose()


def make_user(display_name: str) -> User:
    return User(
        email=f"conversation-api-test-{uuid.uuid4().hex}@example.com",
        password_hash="unused-test-hash",
        display_name=display_name,
    )


@asynccontextmanager
async def make_client(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: uuid.UUID | None,
    app: FastAPI | None = None,
) -> AsyncIterator[AsyncClient]:
    app = app or create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    if user_id is not None:
        app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client

    app.dependency_overrides.clear()


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/v1/conversations"),
        ("POST", "/api/v1/conversations"),
        ("GET", f"/api/v1/conversations/{uuid.uuid4()}/messages"),
        ("POST", f"/api/v1/conversations/{uuid.uuid4()}/messages"),
        ("POST", f"/api/v1/conversations/{uuid.uuid4()}/messages/stream"),
        ("POST", f"/api/v1/conversations/{uuid.uuid4()}/runs/{uuid.uuid4()}/cancel"),
        (
            "GET",
            f"/api/v1/conversations/{uuid.uuid4()}/runs/{uuid.uuid4()}",
        ),
    ],
)
async def test_conversation_api_requires_authentication(
    session_factory: async_sessionmaker[AsyncSession],
    method: str,
    path: str,
) -> None:
    async with make_client(session_factory, user_id=None) as client:
        response = await client.request(
            method,
            path,
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 401


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("GET", "/api/conversations"),
        ("POST", "/api/conversations"),
        ("GET", f"/api/conversations/{uuid.uuid4()}/messages"),
        ("POST", f"/api/conversations/{uuid.uuid4()}/messages"),
        ("POST", f"/api/conversations/{uuid.uuid4()}/messages/stream"),
        ("GET", f"/api/runs/{uuid.uuid4()}"),
    ],
)
async def test_legacy_conversation_and_run_routes_are_removed(
    session_factory: async_sessionmaker[AsyncSession],
    method: str,
    path: str,
) -> None:
    async with session_factory() as session:
        user = make_user("Removed routes")
        session.add(user)
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.request(method, path)

    assert response.status_code == 404


@pytest.mark.anyio
async def test_list_conversations_returns_only_current_user_sorted_by_update(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Current")
        other = make_user("Other")
        session.add_all([user, other])
        await session.flush()
        older = Conversation(
            user_id=user.id,
            title="Older",
            updated_at=datetime.now(UTC) - timedelta(minutes=1),
        )
        newer = Conversation(user_id=user.id, title="Newer", updated_at=datetime.now(UTC))
        foreign = Conversation(user_id=other.id, title="Foreign")
        session.add_all([older, newer, foreign])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.get("/api/v1/conversations")

    assert response.status_code == 200
    assert [item["id"] for item in response.json()] == [str(newer.id), str(older.id)]


@pytest.mark.anyio
async def test_create_conversation_returns_resource_without_messages(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Create")
        session.add(user)
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            "/api/v1/conversations",
            json={"message": " 杭州  两天 "},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 201
    assert response.json()["title"] == "杭州 两天"
    async with session_factory() as session:
        messages = list(
            (
                await session.scalars(
                    select(Message).where(
                        Message.conversation_id == uuid.UUID(response.json()["id"])
                    )
                )
            ).all()
        )
    assert messages == []


@pytest.mark.anyio
async def test_message_history_uses_latest_page_and_stable_cursor(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("History")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="History")
        session.add(conversation)
        await session.flush()
        base = datetime.now(UTC) - timedelta(minutes=3)
        session.add_all(
            [
                Message(
                    conversation_id=conversation.id,
                    role="user",
                    content="one",
                    created_at=base,
                ),
                Message(
                    conversation_id=conversation.id,
                    role="assistant",
                    content="two",
                    created_at=base + timedelta(minutes=1),
                ),
                Message(
                    conversation_id=conversation.id,
                    role="user",
                    content="three",
                    created_at=base + timedelta(minutes=2),
                ),
            ]
        )
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        first = await client.get(f"/api/v1/conversations/{conversation.id}/messages?limit=2")
        cursor = first.json()["next_cursor"]
        second = await client.get(
            f"/api/v1/conversations/{conversation.id}/messages?limit=2&cursor={cursor}"
        )

    assert first.status_code == 200
    assert [item["content"] for item in first.json()["items"]] == ["two", "three"]
    assert first.json()["has_more"] is True
    assert [item["content"] for item in second.json()["items"]] == ["one"]
    assert second.json()["has_more"] is False


@pytest.mark.anyio
async def test_conversation_history_hides_foreign_and_unknown_conversations(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        owner = make_user("Owner")
        attacker = make_user("Attacker")
        session.add_all([owner, attacker])
        await session.flush()
        conversation = Conversation(user_id=owner.id, title="Private")
        session.add(conversation)
        await session.commit()

    async with make_client(session_factory, user_id=attacker.id) as client:
        foreign = await client.get(f"/api/v1/conversations/{conversation.id}/messages")
        missing = await client.get(f"/api/v1/conversations/{uuid.uuid4()}/messages")

    assert foreign.status_code == 404
    assert missing.status_code == 404


@pytest.mark.anyio
async def test_nested_run_api_is_owner_and_conversation_scoped(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        owner = make_user("Run owner")
        attacker = make_user("Run attacker")
        session.add_all([owner, attacker])
        await session.flush()
        conversation = Conversation(user_id=owner.id, title="Run")
        session.add(conversation)
        await session.flush()
        run = AgentRun(
            user_id=owner.id,
            conversation_id=conversation.id,
            provider_name="deepseek",
            model="deepseek-chat",
            status="completed",
            started_at=now,
            finished_at=now,
            duration_ms=10,
            step_count=1,
            input_tokens=5,
            output_tokens=3,
        )
        session.add(run)
        await session.commit()

    async with make_client(session_factory, user_id=owner.id) as client:
        visible = await client.get(f"/api/v1/conversations/{conversation.id}/runs/{run.id}")
        wrong_conversation = await client.get(f"/api/v1/conversations/{uuid.uuid4()}/runs/{run.id}")

    async with make_client(session_factory, user_id=attacker.id) as client:
        foreign = await client.get(f"/api/v1/conversations/{conversation.id}/runs/{run.id}")

    assert visible.status_code == 200
    assert visible.json()["run_id"] == str(run.id)
    assert visible.json()["conversation_id"] == str(conversation.id)
    assert wrong_conversation.status_code == 404
    assert foreign.status_code == 404


@pytest.mark.anyio
async def test_cancel_conversation_run_requests_process_local_cancellation(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Cancel")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="Cancel")
        session.add(conversation)
        await session.flush()
        run = AgentRun(
            user_id=user.id,
            conversation_id=conversation.id,
            provider_name="deepseek",
            model="deepseek-chat",
            status="running",
        )
        session.add(run)
        await session.commit()

    app = create_app()
    task = asyncio.create_task(asyncio.Event().wait())
    control = app.state.run_registry.register(
        RunControl(
            agent_run_id=str(run.id),
            conversation_id=str(conversation.id),
            user_id=str(user.id),
        )
    )
    control.bind_task(task)

    async with make_client(session_factory, user_id=user.id, app=app) as client:
        missing_origin = await client.post(
            f"/api/v1/conversations/{conversation.id}/runs/{run.id}/cancel"
        )
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/runs/{run.id}/cancel",
            headers={"origin": settings.frontend_origin},
        )

    assert missing_origin.status_code == 403
    assert response.status_code == 202
    assert response.json() == {
        "run_id": str(run.id),
        "status": "cancel_requested",
    }
    with pytest.raises(asyncio.CancelledError):
        await task
    app.state.run_registry.remove(str(run.id))


@pytest.mark.anyio
async def test_cancel_conversation_run_does_not_overwrite_terminal_status(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    now = datetime.now(UTC)
    async with session_factory() as session:
        user = make_user("Completed cancel")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="Completed")
        session.add(conversation)
        await session.flush()
        run = AgentRun(
            user_id=user.id,
            conversation_id=conversation.id,
            provider_name="deepseek",
            model="deepseek-chat",
            status="completed",
            started_at=now,
            finished_at=now,
            duration_ms=1,
            step_count=1,
        )
        session.add(run)
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/runs/{run.id}/cancel",
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"


@pytest.mark.anyio
async def test_conversation_writes_require_trusted_origin(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Origin")
        session.add(user)
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        missing = await client.post(
            "/api/v1/conversations",
            json={"message": "杭州"},
        )
        foreign = await client.post(
            "/api/v1/conversations",
            json={"message": "杭州"},
            headers={"origin": "https://attacker.example"},
        )

    assert missing.status_code == 403
    assert foreign.status_code == 403


@pytest.mark.anyio
@pytest.mark.parametrize(
    "path",
    [
        "/api/v1/conversations?limit=0",
        "/api/v1/conversations?limit=51",
        f"/api/v1/conversations/{uuid.uuid4()}/messages?limit=0",
        f"/api/v1/conversations/{uuid.uuid4()}/messages?limit=51",
    ],
)
async def test_conversation_api_rejects_invalid_limit(
    session_factory: async_sessionmaker[AsyncSession],
    path: str,
) -> None:
    async with session_factory() as session:
        user = make_user("Limits")
        session.add(user)
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.get(path)

    assert response.status_code == 422


@pytest.mark.anyio
async def test_conversation_api_rejects_invalid_cursor(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Cursor")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="Cursor")
        session.add(conversation)
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.get(
            f"/api/v1/conversations/{conversation.id}/messages?cursor=invalid"
        )

    assert response.status_code == 422

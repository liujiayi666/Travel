import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from httpx import ASGITransport, AsyncClient
from langchain_core.messages import AIMessage
from langchain_core.messages.ai import UsageMetadata
from langchain_core.runnables import RunnableLambda
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.agent.models import AgentRun
from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.conversations.models import Conversation, Message
from app.core.config import settings
from app.core.db import get_db
from app.llm.errors import LlmProviderError
from app.llm_langchain.dependencies import get_chat_runtime
from app.main import create_app
from app.planner.models import (
    PlannerScopeDecision,
    RequestAssumption,
    RequirementGateResult,
    ValidationIssue,
)


def completed_state(
    message: str,
    *,
    warnings: tuple[ValidationIssue, ...] = (),
    requirement_warnings: tuple[ValidationIssue, ...] = (),
) -> dict[str, object]:
    return {
        "final_message": message,
        "requirements": RequirementGateResult(
            request=None,
            assumptions=(
                RequestAssumption(
                    code="days_defaulted",
                    message="使用应用默认天数。",
                ),
            ),
            warnings=requirement_warnings,
            issues=(),
            clarification_question=None,
            status="request_ready",
        ),
        "plan_issues": warnings,
        "current_day_issues": (),
    }


def clarification_state(message: str) -> dict[str, object]:
    return {
        "final_message": message,
        "requirements": RequirementGateResult(
            request=None,
            assumptions=(),
            warnings=(),
            issues=(
                ValidationIssue(
                    code="destination_missing",
                    message="缺少目的地。",
                ),
            ),
            clarification_question=message,
            status="needs_clarification",
        ),
    }


class FakePlannerChatModel:
    model_name = "test-planner-model"

    def with_structured_output(self, schema, **kwargs):
        del schema, kwargs

        async def respond(messages, **invoke_kwargs):
            del messages, invoke_kwargs
            return {
                "raw": AIMessage(
                    content="",
                    usage_metadata=UsageMetadata(
                        input_tokens=2,
                        output_tokens=1,
                        total_tokens=3,
                    ),
                ),
                "parsed": PlannerScopeDecision(is_travel_planning=True),
                "parsing_error": None,
            }

        return RunnableLambda(respond)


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
                delete(User).where(User.email.like("planner-api-test-%@example.com"))
            )
            await session.commit()
        await engine.dispose()


@asynccontextmanager
async def make_client(
    session_factory: async_sessionmaker[AsyncSession],
    *,
    user_id: uuid.UUID,
) -> AsyncIterator[AsyncClient]:
    app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_current_user] = lambda: SimpleNamespace(id=user_id)
    app.dependency_overrides[get_chat_runtime] = lambda: SimpleNamespace(
        provider="deepseek",
        model=FakePlannerChatModel(),
        max_output_tokens=8192,
    )

    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as client:
        yield client

    app.dependency_overrides.clear()


def make_user() -> User:
    return User(
        id=uuid.uuid4(),
        email=f"planner-api-test-{uuid.uuid4().hex}@example.com",
        password_hash="unused-test-hash",
        display_name="Planner API",
    )


@pytest.mark.anyio
async def test_planner_api_creates_lists_and_reads_empty_history(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user()
        session.add(user)
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        create_response = await client.post(
            "/api/v1/conversations",
            json={"message": "杭州两天"},
            headers={"origin": settings.frontend_origin},
        )
        conversation_id = create_response.json()["id"]
        list_response = await client.get("/api/v1/conversations")
        history_response = await client.get(f"/api/v1/conversations/{conversation_id}/messages")

    assert create_response.status_code == 201
    assert list_response.status_code == 200
    assert [item["id"] for item in list_response.json()] == [conversation_id]
    assert history_response.json() == {
        "items": [],
        "has_more": False,
        "next_cursor": None,
    }


@pytest.mark.anyio
async def test_planner_api_persists_success_and_returns_structured_metadata(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.planner import service as planner_service

    monkeypatch.setattr(
        planner_service.travel_planner_graph,
        "ainvoke",
        AsyncMock(return_value=completed_state("完整旅行计划")),
    )

    async with session_factory() as session:
        user = make_user()
        conversation = Conversation(user_id=user.id, title="杭州两天")
        session.add_all([user, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/messages",
            json={"content": "杭州两天怎么安排？"},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["message"]["content"] == "完整旅行计划"
    assert body["assumptions"][0]["code"] == "days_defaulted"
    assert body["warnings"] == []
    assert body["usage"] == {"input_tokens": 2, "output_tokens": 1}

    async with session_factory() as session:
        messages = list(
            (
                await session.scalars(
                    select(Message)
                    .where(Message.conversation_id == conversation.id)
                    .order_by(Message.created_at.asc())
                )
            ).all()
        )
        run = await session.scalar(
            select(AgentRun).where(AgentRun.conversation_id == conversation.id)
        )

    assert [message.role for message in messages] == ["user", "assistant"]
    assert run is not None
    assert run.status == "completed"
    assert run.assistant_message_id == messages[1].id


@pytest.mark.anyio
async def test_planner_api_skips_graph_for_non_planning_message(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.planner import service as planner_service

    graph_ainvoke = AsyncMock()
    monkeypatch.setattr(
        planner_service.travel_planner_graph,
        "ainvoke",
        graph_ainvoke,
    )
    monkeypatch.setattr(
        planner_service,
        "classify_planner_scope",
        AsyncMock(return_value=PlannerScopeDecision(is_travel_planning=False)),
    )

    async with session_factory() as session:
        user = make_user()
        conversation = Conversation(user_id=user.id, title="问候")
        session.add_all([user, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/messages",
            json={"content": "你好，今天心情怎么样？"},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed"
    assert body["message"]["content"] == planner_service.OUT_OF_SCOPE_MESSAGE
    assert body["plan"] is None
    graph_ainvoke.assert_not_awaited()


@pytest.mark.anyio
async def test_planner_api_returns_clarification(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.planner import service as planner_service

    monkeypatch.setattr(
        planner_service.travel_planner_graph,
        "ainvoke",
        AsyncMock(return_value=clarification_state("请告诉我目的地。")),
    )

    async with session_factory() as session:
        user = make_user()
        conversation = Conversation(user_id=user.id, title="计划")
        session.add_all([user, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/messages",
            json={"content": "帮我规划旅行"},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "needs_clarification"
    assert body["message"]["content"] == "请告诉我目的地。"
    assert body["plan"] is None


@pytest.mark.anyio
async def test_planner_api_returns_warning_status(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.planner import service as planner_service

    issue = ValidationIssue(code="budget_exceeded", message="超过预算。")
    monkeypatch.setattr(
        planner_service.travel_planner_graph,
        "ainvoke",
        AsyncMock(
            return_value=completed_state(
                "降级旅行计划",
                warnings=(issue,),
            )
        ),
    )

    async with session_factory() as session:
        user = make_user()
        conversation = Conversation(user_id=user.id, title="计划")
        session.add_all([user, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/messages",
            json={"content": "杭州两天，预算 100"},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed_with_warnings"
    assert body["warnings"] == [issue.model_dump(mode="json")]


@pytest.mark.anyio
async def test_planner_api_requirement_warnings_set_warning_status(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.planner import service as planner_service

    issue = ValidationIssue(
        code="provider_quality_warning",
        message="Provider returned a non-blocking quality warning.",
    )
    monkeypatch.setattr(
        planner_service.travel_planner_graph,
        "ainvoke",
        AsyncMock(
            return_value=completed_state(
                "旅行计划",
                requirement_warnings=(issue,),
            )
        ),
    )

    async with session_factory() as session:
        user = make_user()
        conversation = Conversation(user_id=user.id, title="计划")
        session.add_all([user, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/messages",
            json={"content": "杭州两天"},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "completed_with_warnings"
    assert body["warnings"] == [issue.model_dump(mode="json")]


@pytest.mark.anyio
async def test_planner_api_failure_leaves_no_half_exchange(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.planner import service as planner_service

    monkeypatch.setattr(
        planner_service.travel_planner_graph,
        "ainvoke",
        AsyncMock(side_effect=LlmProviderError("provider failed")),
    )

    async with session_factory() as session:
        user = make_user()
        conversation = Conversation(user_id=user.id, title="计划")
        session.add_all([user, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/messages",
            json={"content": "杭州两天"},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 502
    assert response.json()["runId"]

    async with session_factory() as session:
        messages = list(
            (
                await session.scalars(
                    select(Message).where(Message.conversation_id == conversation.id)
                )
            ).all()
        )
        run = await session.scalar(
            select(AgentRun).where(AgentRun.conversation_id == conversation.id)
        )

    assert messages == []
    assert run is not None
    assert run.status == "failed"
    assert run.failure_code == "llm_provider_error"


@pytest.mark.anyio
async def test_planner_api_maps_run_timeout_and_persists_failed_run(
    session_factory: async_sessionmaker[AsyncSession],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.planner import service as planner_service

    monkeypatch.setattr(
        planner_service.travel_planner_graph,
        "ainvoke",
        AsyncMock(side_effect=TimeoutError()),
    )

    async with session_factory() as session:
        user = make_user()
        conversation = Conversation(user_id=user.id, title="计划")
        session.add_all([user, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=user.id) as client:
        response = await client.post(
            f"/api/v1/conversations/{conversation.id}/messages",
            json={"content": "杭州两天"},
            headers={"origin": settings.frontend_origin},
        )

    assert response.status_code == 504

    async with session_factory() as session:
        run = await session.scalar(
            select(AgentRun).where(AgentRun.conversation_id == conversation.id)
        )

    assert run is not None
    assert run.status == "failed"
    assert run.failure_code == "llm_timeout"


@pytest.mark.anyio
async def test_planner_api_hides_foreign_conversation(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        owner = make_user()
        other = make_user()
        conversation = Conversation(user_id=owner.id, title="私有计划")
        session.add_all([owner, other, conversation])
        await session.commit()

    async with make_client(session_factory, user_id=other.id) as client:
        response = await client.get(f"/api/v1/conversations/{conversation.id}/messages")

    assert response.status_code == 404

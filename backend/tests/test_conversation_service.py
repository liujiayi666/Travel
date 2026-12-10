import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.models import User
from app.conversations.errors import ConversationBusyError, ConversationNotFoundError
from app.conversations.models import Conversation, Message
from app.conversations.service import (
    DEFAULT_CONVERSATION_TITLE,
    MAX_TITLE_CHARS,
    build_conversation_title,
    prepare_conversation_run,
    release_conversation_lease_safely,
)
from app.core.config import Settings, settings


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
                delete(User).where(User.email.like("conversation-service-test-%@example.com"))
            )
            await session.commit()
        await engine.dispose()


def make_user(display_name: str) -> User:
    return User(
        email=f"conversation-service-test-{uuid.uuid4().hex}@example.com",
        password_hash="unused-test-hash",
        display_name=display_name,
    )


def test_build_conversation_title_uses_first_message_content() -> None:
    content = f"  {'杭州周末行程' * 12}  "

    title = build_conversation_title(content)

    assert title == " ".join(content.split())[:MAX_TITLE_CHARS]
    assert len(title) == MAX_TITLE_CHARS
    assert build_conversation_title(" 杭州  周末 ") == "杭州 周末"
    assert build_conversation_title("   ") == DEFAULT_CONVERSATION_TITLE


def test_settings_reject_non_positive_context_limits() -> None:
    with pytest.raises(ValidationError):
        Settings(chat_context_max_messages=0)
    with pytest.raises(ValidationError):
        Settings(chat_context_max_chars=0)
    with pytest.raises(ValidationError):
        Settings(agent_max_total_tokens=0)
    with pytest.raises(ValidationError):
        Settings(llm_timeout=30, conversation_lease_seconds=30)


def test_settings_require_complete_llm_pricing_pair() -> None:
    with pytest.raises(ValidationError, match="must be configured together"):
        Settings(llm_input_cost_per_million_usd=Decimal(1))
    with pytest.raises(ValidationError, match="must be configured together"):
        Settings(llm_output_cost_per_million_usd=Decimal(2))

    configured = Settings(
        llm_input_cost_per_million_usd=Decimal(1),
        llm_output_cost_per_million_usd=Decimal(2),
    )

    assert configured.llm_input_cost_per_million_usd == Decimal(1)
    assert configured.llm_output_cost_per_million_usd == Decimal(2)


@pytest.mark.anyio
async def test_prepare_conversation_run_claims_lease_and_loads_history(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Prepared run")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="杭州")
        session.add(conversation)
        await session.flush()
        older = Message(
            conversation_id=conversation.id,
            role="user",
            content="旧消息",
            created_at=datetime.now(UTC) - timedelta(seconds=1),
        )
        newer = Message(
            conversation_id=conversation.id,
            role="assistant",
            content="新消息",
            created_at=datetime.now(UTC),
        )
        session.add_all([older, newer])
        await session.commit()

        prepared = await prepare_conversation_run(
            session,
            user_id=user.id,
            conversation_id=conversation.id,
            content="继续规划",
        )

        assert session.in_transaction() is False
        assert [message.content for message in prepared.history_messages] == [
            "旧消息",
            "新消息",
        ]
        assert prepared.runtime_context.user_id == user.id

        stored = await session.scalar(
            select(Conversation).where(Conversation.id == conversation.id)
        )

    assert stored is not None
    assert stored.processing_token == prepared.lease_token
    assert stored.processing_expires_at is not None


@pytest.mark.anyio
async def test_prepare_conversation_run_rejects_concurrent_sender(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Concurrent sender")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="并发")
        session.add(conversation)
        await session.commit()

        await prepare_conversation_run(
            session,
            user_id=user.id,
            conversation_id=conversation.id,
            content="第一条",
        )

        with pytest.raises(ConversationBusyError):
            await prepare_conversation_run(
                session,
                user_id=user.id,
                conversation_id=conversation.id,
                content="第二条",
            )


@pytest.mark.anyio
async def test_expired_lease_can_be_reclaimed(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Expired lease")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="过期")
        session.add(conversation)
        await session.commit()

        first = await prepare_conversation_run(
            session,
            user_id=user.id,
            conversation_id=conversation.id,
            content="第一次",
        )
        await session.execute(
            update(Conversation)
            .where(Conversation.id == conversation.id)
            .values(processing_expires_at=datetime.now(UTC) - timedelta(seconds=1))
        )
        await session.commit()

        second = await prepare_conversation_run(
            session,
            user_id=user.id,
            conversation_id=conversation.id,
            content="接管",
        )

    assert second.lease_token != first.lease_token


@pytest.mark.anyio
async def test_release_lease_is_fenced_by_token(
    session_factory: async_sessionmaker[AsyncSession],
) -> None:
    async with session_factory() as session:
        user = make_user("Lease fencing")
        session.add(user)
        await session.flush()
        conversation = Conversation(user_id=user.id, title="fencing")
        session.add(conversation)
        await session.commit()

        prepared = await prepare_conversation_run(
            session,
            user_id=user.id,
            conversation_id=conversation.id,
            content="生成",
        )
        await release_conversation_lease_safely(
            session,
            conversation_id=conversation.id,
            lease_token=uuid.uuid4(),
        )
        still_leased = await session.scalar(
            select(Conversation.processing_token).where(Conversation.id == conversation.id)
        )
        await release_conversation_lease_safely(
            session,
            conversation_id=conversation.id,
            lease_token=prepared.lease_token,
        )
        released = await session.scalar(
            select(Conversation.processing_token).where(Conversation.id == conversation.id)
        )

    assert still_leased == prepared.lease_token
    assert released is None


@pytest.mark.anyio
async def test_prepare_conversation_run_hides_foreign_conversation(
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

        with pytest.raises(ConversationNotFoundError):
            await prepare_conversation_run(
                session,
                user_id=attacker.id,
                conversation_id=conversation.id,
                content="越权",
            )

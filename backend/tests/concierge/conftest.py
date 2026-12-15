import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.auth.models import User
from app.conversations.models import Conversation
from app.core.config import settings


@dataclass(frozen=True, slots=True)
class ConciergeTestDatabase:
    session_factory: async_sessionmaker[AsyncSession]
    user_id: uuid.UUID
    conversation_id: uuid.UUID


@pytest.fixture
async def concierge_db() -> AsyncIterator[ConciergeTestDatabase]:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
        autoflush=False,
    )
    user_id = uuid.uuid4()
    conversation_id = uuid.uuid4()

    async with factory() as session:
        session.add_all(
            [
                User(
                    id=user_id,
                    email=f"concierge-test-{user_id.hex}@example.com",
                    password_hash="unused-test-hash",
                    display_name="Concierge Test",
                ),
                Conversation(
                    id=conversation_id,
                    user_id=user_id,
                    title="Concierge Test",
                ),
            ]
        )
        await session.commit()

    try:
        yield ConciergeTestDatabase(
            session_factory=factory,
            user_id=user_id,
            conversation_id=conversation_id,
        )
    finally:
        async with factory() as session:
            await session.execute(delete(User).where(User.id == user_id))
            await session.commit()
        await engine.dispose()

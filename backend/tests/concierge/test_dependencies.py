import uuid

import pytest
from sqlalchemy import delete
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

from app.agents.concierge.dependencies import require_owned_conversation
from app.auth.models import User
from app.conversations.errors import ConversationNotFoundError
from app.conversations.models import Conversation
from app.core.config import settings


@pytest.mark.anyio
async def test_owned_conversation_accepts_owner_and_hides_foreign_conversation() -> None:
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
        autoflush=False,
    )
    user_ids: set[uuid.UUID] = set()

    try:
        async with factory() as session:
            owner = User(
                id=uuid.uuid4(),
                email=f"concierge-owner-{uuid.uuid4().hex}@example.com",
                password_hash="unused-test-hash",
                display_name="Concierge Owner",
            )
            outsider = User(
                id=uuid.uuid4(),
                email=f"concierge-outsider-{uuid.uuid4().hex}@example.com",
                password_hash="unused-test-hash",
                display_name="Concierge Outsider",
            )
            conversation = Conversation(
                id=uuid.uuid4(),
                user_id=owner.id,
                title="Owned conversation",
            )
            session.add_all([owner, outsider, conversation])
            await session.commit()
            user_ids = {owner.id, outsider.id}

        async with factory() as session:
            await require_owned_conversation(
                conversation.id,
                session=session,
                user=owner,
            )

            with pytest.raises(ConversationNotFoundError):
                await require_owned_conversation(
                    conversation.id,
                    session=session,
                    user=outsider,
                )
    finally:
        if user_ids:
            async with factory() as session:
                await session.execute(delete(User).where(User.id.in_(user_ids)))
                await session.commit()
        await engine.dispose()

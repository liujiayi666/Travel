import uuid
from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.models import User
from app.conversations.errors import ConversationNotFoundError
from app.conversations.models import Conversation
from app.core.db import get_db


async def require_owned_conversation(
    conversation_id: uuid.UUID,
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> None:
    owned_conversation_id = await session.scalar(
        select(Conversation.id).where(
            Conversation.id == conversation_id,
            Conversation.user_id == user.id,
        )
    )

    if owned_conversation_id is None:
        raise ConversationNotFoundError()

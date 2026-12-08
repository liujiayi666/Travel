import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_trusted_origin
from app.auth.models import User
from app.conversations.router import get_conversations, get_messages_of_conversation
from app.conversations.schemas import (
    AssistantMessageResponse,
    ConversationCreateRequest,
    ConversationResponse,
    MessagePageResponse,
    SendMessageRequest,
)
from app.conversations.service import create_conversation
from app.core.db import get_db
from app.llm_langchain.dependencies import get_chat_runtime
from app.llm_langchain.factory import ChatRuntime
from app.planner.schemas import PlannerSendMessageResponse
from app.planner.service import send_planner_message

router = APIRouter(prefix="/api/v1/conversations", tags=["planner"])


@router.get("", response_model=list[ConversationResponse])
async def list_planner_conversations(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
):
    return await get_conversations(
        session=session,
        user=user,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_trusted_origin)],
)
async def create_planner_conversation(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    payload: ConversationCreateRequest,
):
    return await create_conversation(
        session,
        user_id=user.id,
        message=payload.message,
    )


@router.get(
    "/{conversation_id}/messages",
    response_model=MessagePageResponse,
)
async def get_planner_messages_of_conversation(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    conversation_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
):
    return await get_messages_of_conversation(
        session=session,
        user=user,
        conversation_id=conversation_id,
        limit=limit,
        cursor=cursor,
    )


@router.post(
    "/{conversation_id}/messages",
    response_model=PlannerSendMessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_trusted_origin)],
)
async def send_planner_conversation_message(
    session: Annotated[AsyncSession, Depends(get_db)],
    conversation_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    payload: SendMessageRequest,
    chat_runtime: Annotated[ChatRuntime, Depends(get_chat_runtime)],
):
    result = await send_planner_message(
        session,
        chat_runtime=chat_runtime,
        user_id=user.id,
        conversation_id=conversation_id,
        content=payload.content,
    )
    return PlannerSendMessageResponse(
        run_id=result.run_id,
        status=result.status,
        message=AssistantMessageResponse(
            role=result.message.role,
            content=result.message.content,
        ),
        plan=result.plan,
        assumptions=list(result.assumptions),
        warnings=list(result.warnings),
        usage=result.usage,
    )

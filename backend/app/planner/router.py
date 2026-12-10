import uuid
from contextlib import aclosing
from typing import Annotated

from ag_ui.core import RunAgentInput
from ag_ui.encoder import EventEncoder
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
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
from app.planner.ag_ui_service import (
    latest_ag_ui_user_content,
    stream_planner_ag_ui,
)
from app.planner.schemas import PlannerSendMessageResponse
from app.planner.service import send_planner_message
from app.planner.streaming import cancel_on_close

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
    request: Request,
    chat_runtime: Annotated[ChatRuntime, Depends(get_chat_runtime)],
):
    graph = request.app.state.travel_planner_graph
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Travel planner is not configured.",
        )
    result = await send_planner_message(
        session,
        chat_runtime=chat_runtime,
        user_id=user.id,
        conversation_id=conversation_id,
        content=payload.content,
        graph=graph,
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


@router.post(
    "/{conversation_id}/messages/stream",
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_trusted_origin)],
)
async def stream_planner_conversation_message(
    session: Annotated[AsyncSession, Depends(get_db)],
    conversation_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    payload: RunAgentInput,
    request: Request,
    chat_runtime: Annotated[ChatRuntime, Depends(get_chat_runtime)],
):
    if payload.thread_id != str(conversation_id):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="threadId must match the conversation ID.",
        )

    protocol_run_id = payload.run_id.strip()
    if not protocol_run_id or len(protocol_run_id) > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="runId must be between 1 and 200 characters.",
        )

    try:
        content = latest_ag_ui_user_content(payload)
    except (ValueError, AttributeError):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid AG-UI run input.",
        ) from None

    graph = request.app.state.travel_planner_graph
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Travel planner is not configured.",
        )
    encoder = EventEncoder(accept=request.headers.get("accept", "text/event-stream"))

    async def event_stream():
        async with aclosing(
            cancel_on_close(
                stream_planner_ag_ui(
                    session,
                    chat_runtime=chat_runtime,
                    user_id=user.id,
                    conversation_id=conversation_id,
                    content=content,
                    graph=graph,
                    protocol_run_id=protocol_run_id,
                )
            )
        ) as events:
            async for event in events:
                yield encoder.encode(event)

    return StreamingResponse(
        event_stream(),
        media_type=encoder.get_content_type(),
    )

import uuid
from contextlib import aclosing
from typing import Annotated

from ag_ui.core import RunAgentInput
from ag_ui.encoder import EventEncoder
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.trace_service import get_agent_run
from app.auth.dependencies import get_current_user, require_trusted_origin
from app.auth.models import User
from app.conversations.ag_ui_service import latest_ag_ui_user_content, stream_planner_ag_ui
from app.conversations.pagination import InvalidMessageCursorError
from app.conversations.planner_service import send_planner_message
from app.conversations.run_presenter import to_agent_run_response
from app.conversations.run_schemas import AgentRunResponse
from app.conversations.schemas import (
    AssistantMessageResponse,
    ConversationCreateRequest,
    ConversationResponse,
    MessagePageResponse,
    MessageResponse,
    PlannerSendMessageResponse,
    SendMessageRequest,
)
from app.conversations.service import (
    create_conversation,
    list_conversations,
    list_messages,
    prepare_conversation_run,
)
from app.core.db import get_db
from app.llm_langchain.dependencies import get_chat_runtime
from app.llm_langchain.factory import ChatRuntime
from app.planner.streaming import cancel_on_close

router = APIRouter(prefix="/api/v1/conversations", tags=["conversations"])


@router.get("", response_model=list[ConversationResponse])
async def get_conversations(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(default=20, ge=1, le=50),
    offset: int = Query(default=0, ge=0),
):
    return await list_conversations(
        session=session,
        user_id=user.id,
        limit=limit,
        offset=offset,
    )


@router.post(
    "",
    response_model=ConversationResponse,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_trusted_origin)],
)
async def create_new_conversation(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    payload: ConversationCreateRequest,
):
    return await create_conversation(
        session,
        user_id=user.id,
        message=payload.message,
    )


@router.get("/{conversation_id}/messages", response_model=MessagePageResponse)
async def get_messages_of_conversation(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    conversation_id: uuid.UUID,
    limit: int = Query(default=20, ge=1, le=50),
    cursor: Annotated[str | None, Query(min_length=1, max_length=512)] = None,
):
    try:
        page = await list_messages(
            session,
            conversation_id=conversation_id,
            user_id=user.id,
            limit=limit,
            cursor=cursor,
        )
    except InvalidMessageCursorError:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="Invalid message cursor.",
        ) from None

    return MessagePageResponse(
        items=[MessageResponse.model_validate(message) for message in page.items],
        has_more=page.has_more,
        next_cursor=page.next_cursor,
    )


@router.get(
    "/{conversation_id}/runs/{run_id}",
    response_model=AgentRunResponse,
)
async def get_conversation_run(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    conversation_id: uuid.UUID,
    run_id: uuid.UUID,
):
    agent_run, tool_calls = await get_agent_run(
        session,
        user_id=user.id,
        conversation_id=conversation_id,
        run_id=run_id,
    )
    return to_agent_run_response(agent_run, tool_calls)


@router.post(
    "/{conversation_id}/messages",
    response_model=PlannerSendMessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_trusted_origin)],
)
async def send_conversation_message(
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
            role="assistant",
            content=result.message_content,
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
async def stream_conversation_message(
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
    prepared = await prepare_conversation_run(
        session,
        user_id=user.id,
        conversation_id=conversation_id,
        content=content,
    )
    encoder = EventEncoder(accept=request.headers.get("accept", "text/event-stream"))

    async def event_stream():
        async with aclosing(
            cancel_on_close(
                stream_planner_ag_ui(
                    session,
                    chat_runtime=chat_runtime,
                    prepared=prepared,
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

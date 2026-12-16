import uuid
from contextlib import aclosing
from typing import Annotated

from ag_ui.core import RunAgentInput
from ag_ui.encoder import EventEncoder
from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from langgraph.types import Command
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.concierge.ag_ui_service import (
    ConciergeResumeConflictError,
    ConciergeResumeInputError,
    latest_ag_ui_user_content,
    load_concierge_resume_input,
    stream_concierge_ag_ui,
)
from app.agents.concierge.dependencies import require_owned_conversation
from app.agents.concierge.service import (
    prepare_concierge_resume_run,
    prepare_concierge_run,
)
from app.agents.planner.streaming import ClosingStreamingResponse, cancel_on_close
from app.agents.run_registry import RunControl
from app.agents.trace_service import get_agent_run
from app.auth.dependencies import get_current_user, require_trusted_origin
from app.auth.models import User
from app.conversations.pagination import InvalidMessageCursorError
from app.conversations.planner_service import send_planner_message
from app.conversations.run_presenter import to_agent_run_response
from app.conversations.run_schemas import AgentRunResponse
from app.conversations.schemas import (
    AssistantMessageResponse,
    CancelRunResponse,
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
)
from app.core.db import get_db
from app.llm_langchain.dependencies import get_chat_runtime
from app.llm_langchain.factory import ChatRuntime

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
    "/{conversation_id}/runs/{run_id}/cancel",
    response_model=CancelRunResponse,
    status_code=status.HTTP_202_ACCEPTED,
    dependencies=[
        Depends(require_trusted_origin),
        Depends(require_owned_conversation),
    ],
)
async def cancel_conversation_run(
    conversation_id: uuid.UUID,
    run_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    session: Annotated[AsyncSession, Depends(get_db)],
    request: Request,
    response: Response,
):
    agent_run, _ = await get_agent_run(
        session,
        user_id=user.id,
        conversation_id=conversation_id,
        run_id=run_id,
    )
    if agent_run.status != "running":
        response.status_code = status.HTTP_200_OK
        return CancelRunResponse(run_id=run_id, status=agent_run.status)

    registry = request.app.state.run_registry
    if not registry.request_cancel(str(run_id)):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Run is already completing.",
        )

    return CancelRunResponse(
        run_id=run_id,
        status="cancel_requested",
    )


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
    dependencies=[
        Depends(require_trusted_origin),
        Depends(require_owned_conversation),
    ],
)
async def stream_conversation_message(
    session: Annotated[AsyncSession, Depends(get_db)],
    conversation_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    payload: RunAgentInput,
    request: Request,
    chat_runtime: Annotated[ChatRuntime, Depends(get_chat_runtime)],
):
    graph = getattr(request.app.state, "concierge_graph", None)
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Travel concierge is not configured.",
        )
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
    payload = payload.model_copy(update={"run_id": protocol_run_id})
    resume_command: Command | None = None

    if payload.resume:
        try:
            resume_input = await load_concierge_resume_input(
                graph,
                user_id=user.id,
                input_data=payload,
            )
        except ConciergeResumeConflictError as exc:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=str(exc),
            ) from None
        except ConciergeResumeInputError as exc:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=str(exc),
            ) from None
        active = await prepare_concierge_resume_run(
            session,
            user_id=user.id,
            conversation_id=conversation_id,
            content=resume_input.content,
            user_message_id=resume_input.user_message_id,
            provider_name=chat_runtime.provider,
            model=chat_runtime.model.model_name,
        )
        resume_command = Command(
            resume=resume_input.resume_value,
        )
    else:
        try:
            content = latest_ag_ui_user_content(payload)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Invalid AG-UI run input.",
            ) from None

        active = await prepare_concierge_run(
            session,
            user_id=user.id,
            conversation_id=conversation_id,
            content=content,
            provider_name=chat_runtime.provider,
            model=chat_runtime.model.model_name,
        )

    weather_provider = getattr(request.app.state, "concierge_weather_provider", None)
    places_provider = getattr(request.app.state, "concierge_places_provider", None)
    mcp_tools = getattr(request.app.state, "concierge_mcp_tools", ())
    encoder = EventEncoder(accept=request.headers.get("accept", "text/event-stream"))
    run_control = request.app.state.run_registry.register(
        RunControl(
            agent_run_id=str(active.agent_run.id),
            conversation_id=str(conversation_id),
            user_id=str(user.id),
        )
    )

    async def event_stream():
        try:
            async with aclosing(
                cancel_on_close(
                    stream_concierge_ag_ui(
                        session,
                        graph=graph,
                        conversation_id=conversation_id,
                        user_id=user.id,
                        input_data=payload,
                        chat_runtime=chat_runtime,
                        concierge_prepared_run=active,
                        places_provider=places_provider,
                        weather_provider=weather_provider,
                        mcp_tools=mcp_tools,
                        resume_command=resume_command,
                        run_control=run_control,
                    )
                )
            ) as events:
                async for event in events:
                    yield encoder.encode(event)
        finally:
            request.app.state.run_registry.remove(str(active.agent_run.id))

    return ClosingStreamingResponse(
        event_stream(),
        media_type=encoder.get_content_type(),
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

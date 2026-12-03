import json
import logging
import uuid
from contextlib import aclosing
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.agent.errors import AgentRunError
from app.agent.events import (
    AgentEvent,
    AgentRunStartedEvent,
    ToolCompletedEvent,
    ToolFailedEvent,
    ToolStartedEvent,
)
from app.agent.tools.dependencies import get_tool_registry
from app.agent.tools.errors import ToolError
from app.agent.tools.registry import ToolRegistry
from app.auth.dependencies import get_current_user, require_trusted_origin
from app.auth.models import User
from app.conversations.errors import ConversationBusyError
from app.conversations.pagination import InvalidMessageCursorError
from app.conversations.presenter import to_send_message_response
from app.conversations.schemas import (
    ConversationCreateRequest,
    ConversationResponse,
    MessagePageResponse,
    MessageResponse,
    SendMessageRequest,
    SendMessageResponse,
)
from app.conversations.service import (
    MessageExchangeCompleted,
    create_conversation,
    list_conversations,
    list_messages,
    prepare_message_stream,
    send_message,
    stream_agent_message,
)
from app.core.db import get_db
from app.llm.contracts import LlmProvider, LlmTextDelta
from app.llm.dependencies import get_llm_provider
from app.llm.errors import LlmProviderError, LlmTimeoutError

router = APIRouter(prefix="/api/conversations", tags=["conversations"])
logger = logging.getLogger(__name__)


def encode_sse_event(event: str, data: dict[str, object]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@router.get("", response_model=list[ConversationResponse])
async def get_conversations(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    limit: int = Query(
        default=20,
        ge=1,
        le=50,
    ),
    offset: int = Query(default=0, ge=0),
):
    conversationList = await list_conversations(
        session=session, user_id=user.id, limit=limit, offset=offset
    )
    return conversationList


@router.get("/{conversation_id}/messages", response_model=MessagePageResponse)
async def get_messages_of_conversation(
    session: Annotated[AsyncSession, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
    conversation_id: uuid.UUID,
    limit: int = Query(
        default=20,
        ge=1,
        le=50,
    ),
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


@router.post(
    "/{conversation_id}/messages",
    response_model=SendMessageResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(require_trusted_origin)],
)
async def send_conversation_message(
    session: Annotated[AsyncSession, Depends(get_db)],
    conversation_id: uuid.UUID,
    user: Annotated[User, Depends(get_current_user)],
    payload: SendMessageRequest,
    provider: Annotated[LlmProvider, Depends(get_llm_provider)],
    tool_registry: Annotated[ToolRegistry, Depends(get_tool_registry)],
):
    result = await send_message(
        session,
        provider,
        conversation_id=conversation_id,
        user_id=user.id,
        content=payload.content,
        tool_registry=tool_registry,
    )
    return to_send_message_response(
        result.message,
        run_id=result.run_id,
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
    payload: SendMessageRequest,
    provider: Annotated[LlmProvider, Depends(get_llm_provider)],
    tool_registry: Annotated[
        ToolRegistry,
        Depends(get_tool_registry),
    ],
):
    prepared = await prepare_message_stream(
        session,
        user_id=user.id,
        conversation_id=conversation_id,
        content=payload.content,
    )

    async def event_stream():
        run_id: str | None = None

        try:
            async with aclosing(
                stream_agent_message(
                    session,
                    provider,
                    prepared_message_stream=prepared,
                    tool_registry=tool_registry,
                )
            ) as message_stream:
                async for event in message_stream:
                    if isinstance(event, AgentRunStartedEvent):
                        if run_id is not None:
                            raise LlmProviderError("Agent run started more than once")

                        run_id = str(event.run_id)
                        yield encode_sse_event(
                            "run.started",
                            {
                                "runId": run_id,
                                "conversationId": str(conversation_id),
                            },
                        )
                        continue

                    if run_id is None:
                        raise LlmProviderError("Agent event arrived before run start")

                    if isinstance(event, LlmTextDelta):
                        yield encode_sse_event(
                            "text.delta",
                            {
                                "runId": run_id,
                                "delta": event.text,
                            },
                        )
                        continue

                    if isinstance(event, MessageExchangeCompleted):
                        yield encode_sse_event(
                            "run.completed",
                            {
                                "runId": run_id,
                                "userMessage": MessageResponse.model_validate(
                                    event.user_message
                                ).model_dump(mode="json"),
                                "assistantMessage": MessageResponse.model_validate(
                                    event.assistant_message
                                ).model_dump(mode="json"),
                            },
                        )
                        continue

                    event_name, payload = encode_agent_sse_event(
                        run_id,
                        event,
                    )
                    yield encode_sse_event(event_name, payload)

        except LlmTimeoutError:
            yield encode_sse_event(
                "run.failed",
                {
                    "runId": run_id,
                    "code": "provider_timeout",
                    "message": "The language model request timed out.",
                },
            )
        except ConversationBusyError:
            yield encode_sse_event(
                "run.failed",
                {
                    "runId": run_id,
                    "code": "conversation_busy",
                    "message": "The conversation changed while generating.",
                },
            )
        except LlmProviderError as exc:
            cause = exc.__cause__
            logger.warning(
                "LLM stream failed run_id=%s error_type=%s status_code=%s error=%s",
                run_id,
                type(cause).__name__ if cause is not None else type(exc).__name__,
                getattr(cause, "status_code", None),
                str(exc),
            )
            yield encode_sse_event(
                "run.failed",
                {
                    "runId": run_id,
                    "code": "provider_error",
                    "message": "The language model could not finish the response.",
                },
            )
        except ToolError as exc:
            yield encode_sse_event(
                "run.failed",
                {
                    "runId": run_id,
                    "code": exc.code,
                    "message": "A required tool could not finish.",
                },
            )
        except AgentRunError as exc:
            yield encode_sse_event(
                "run.failed",
                {
                    "runId": run_id,
                    "code": exc.code,
                    "message": "The agent could not complete the response.",
                },
            )
        except Exception as exc:  # noqa: BLE001 - SSE cannot change HTTP status after it starts
            logger.error(
                "Streaming conversation message failed run_id=%s error_type=%s",
                run_id,
                type(exc).__name__,
            )
            yield encode_sse_event(
                "run.failed",
                {
                    "runId": run_id,
                    "code": "internal_error",
                    "message": "The response could not be completed.",
                },
            )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def encode_agent_sse_event(
    run_id: str,
    event: AgentEvent,
) -> tuple[str, dict[str, object]]:
    if isinstance(event, ToolStartedEvent):
        return (
            "tool.started",
            {
                "runId": run_id,
                "step": event.step,
                "callId": event.call_id,
                "toolName": event.tool_name,
            },
        )

    if isinstance(event, ToolCompletedEvent):
        return (
            "tool.completed",
            {
                "runId": run_id,
                "step": event.step,
                "callId": event.call_id,
                "toolName": event.tool_name,
                "status": event.status,
                "errorCode": event.error_code,
                "durationMs": event.duration_ms,
            },
        )

    if isinstance(event, ToolFailedEvent):
        return (
            "tool.failed",
            {
                "runId": run_id,
                "step": event.step,
                "callId": event.call_id,
                "toolName": event.tool_name,
                "phase": event.phase,
                "errorCode": event.error_code,
                "durationMs": event.duration_ms,
            },
        )

    raise TypeError(f"Unsupported Agent event: {type(event).__name__}")

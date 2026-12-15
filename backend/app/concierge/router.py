import uuid
from contextlib import aclosing
from typing import Annotated

from ag_ui.core import RunAgentInput
from ag_ui.encoder import EventEncoder
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, require_trusted_origin
from app.auth.models import User
from app.concierge.ag_ui_service import latest_ag_ui_user_content, stream_concierge_ag_ui
from app.concierge.service import prepare_concierge_run
from app.core.db import get_db
from app.llm_langchain.dependencies import get_chat_runtime
from app.llm_langchain.factory import ChatRuntime

router = APIRouter(prefix="/api/v1/concierge", tags=["concierge"])


@router.post(
    "/conversations/{conversation_id}/agent",
    status_code=status.HTTP_200_OK,
    dependencies=[
        Depends(require_trusted_origin),
    ],
)
async def stream_concierge_agent(
    session: Annotated[AsyncSession, Depends(get_db)],
    conversation_id: uuid.UUID,
    payload: RunAgentInput,
    request: Request,
    user: Annotated[User, Depends(get_current_user)],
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
            detail="threadId must match the Conversation ID.",
        )

    protocol_run_id = payload.run_id.strip()
    if not protocol_run_id or len(protocol_run_id) > 200:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="runId must be between 1 and 200 characters.",
        )

    payload = payload.model_copy(update={"run_id": protocol_run_id})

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
    weather_provider = getattr(
        request.app.state,
        "concierge_weather_provider",
        None,
    )
    places_provider = getattr(
        request.app.state,
        "concierge_places_provider",
        None,
    )
    encoder = EventEncoder(
        accept=request.headers.get("accept", "text/event-stream"),
    )

    mcp_tools = getattr(
        request.app.state,
        "concierge_mcp_tools",
        (),
    )

    async def event_stream():
        async with aclosing(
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
            )
        ) as events:
            async for event in events:
                yield encoder.encode(event)

    return StreamingResponse(
        event_stream(),
        media_type=encoder.get_content_type(),
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )

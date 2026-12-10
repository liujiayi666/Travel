import uuid
from collections.abc import AsyncGenerator

from ag_ui.core import (
    BaseEvent,
    MessagesSnapshotEvent,
    RunAgentInput,
    RunErrorEvent,
    RunFinishedEvent,
    RunStartedEvent,
    TextMessageContentEvent,
    TextMessageEndEvent,
    TextMessageStartEvent,
)
from ag_ui.core import UserMessage as AGUIUserMessage
from sqlalchemy.ext.asyncio import AsyncSession

from app.conversations.service import failure_code, list_messages
from app.core.config import settings
from app.llm_langchain.factory import ChatRuntime
from app.planner.ag_ui_mapper import ConversationAgUiMapper
from app.planner.service import send_planner_message


def latest_ag_ui_user_content(input_data: RunAgentInput) -> str:
    for message in reversed(input_data.messages):
        if isinstance(message, AGUIUserMessage):
            if not isinstance(message.content, str) or not message.content.strip():
                raise ValueError("The latest user message must contain text")
            return message.content.strip()
    raise ValueError("RunAgentInput must contain a user message")


async def stream_planner_ag_ui(
    session: AsyncSession,
    *,
    chat_runtime: ChatRuntime,
    user_id: uuid.UUID,
    conversation_id: uuid.UUID,
    content: str,
    graph,
    protocol_run_id: str,
) -> AsyncGenerator[BaseEvent, None]:
    """Run the same planner graph used by the JSON endpoint and adapt its result to AG-UI."""
    yield RunStartedEvent(
        thread_id=str(conversation_id),
        run_id=protocol_run_id,
    )
    try:
        result = await send_planner_message(
            session,
            chat_runtime=chat_runtime,
            user_id=user_id,
            conversation_id=conversation_id,
            content=content,
            graph=graph,
        )
    except Exception as exc:  # noqa: BLE001 - convert producer failure into RUN_ERROR
        yield RunErrorEvent(
            code=failure_code(exc),
            message="The travel planner could not complete this request.",
        )
        return

    history_page = await list_messages(
        session,
        conversation_id=conversation_id,
        user_id=user_id,
        limit=settings.chat_context_max_messages,
    )
    mapper = ConversationAgUiMapper()
    message_id = str(result.assistant_message.id)
    yield TextMessageStartEvent(message_id=message_id, role="assistant")
    yield TextMessageContentEvent(message_id=message_id, delta=result.message.content)
    yield TextMessageEndEvent(message_id=message_id)
    yield MessagesSnapshotEvent(
        metadata={"source": "conversation-service"},
        messages=[mapper.to_agui(message) for message in history_page.items],
    )
    yield RunFinishedEvent(
        thread_id=str(conversation_id),
        run_id=protocol_run_id,
        usage=[],
    )

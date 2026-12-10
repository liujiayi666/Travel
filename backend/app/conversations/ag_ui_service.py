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

from app.conversations.ag_ui_mapper import ConversationAgUiMapper
from app.conversations.planner_service import send_planner_message
from app.conversations.service import PreparedConversationRun, failure_code, list_messages
from app.core.config import settings
from app.llm_langchain.factory import ChatRuntime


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
    prepared: PreparedConversationRun,
    graph,
    protocol_run_id: str,
) -> AsyncGenerator[BaseEvent, None]:
    """Run the same persisted planner graph used by the JSON endpoint."""
    yield RunStartedEvent(
        thread_id=str(prepared.conversation.id),
        run_id=protocol_run_id,
    )
    try:
        result = await send_planner_message(
            session,
            chat_runtime=chat_runtime,
            user_id=prepared.runtime_context.user_id,
            conversation_id=prepared.conversation.id,
            content=prepared.content,
            graph=graph,
            prepared=prepared,
        )
    except Exception as exc:  # noqa: BLE001 - convert producer failure into RUN_ERROR
        yield RunErrorEvent(
            code=failure_code(exc),
            message="The travel planner could not complete this request.",
        )
        return

    history_page = await list_messages(
        session,
        conversation_id=prepared.conversation.id,
        user_id=prepared.runtime_context.user_id,
        limit=settings.chat_context_max_messages,
    )
    mapper = ConversationAgUiMapper()
    message_id = str(result.assistant_message.id)
    yield TextMessageStartEvent(message_id=message_id, role="assistant")
    yield TextMessageContentEvent(message_id=message_id, delta=result.message_content)
    yield TextMessageEndEvent(message_id=message_id)
    yield MessagesSnapshotEvent(
        metadata={"source": "conversation-service"},
        messages=[mapper.to_agui(message) for message in history_page.items],
    )
    yield RunFinishedEvent(
        thread_id=str(prepared.conversation.id),
        run_id=protocol_run_id,
        usage=[],
    )

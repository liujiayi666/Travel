"""Map persisted conversation messages into AG-UI messages."""

import uuid
from collections.abc import Sequence

from ag_ui.core import (
    AssistantMessage as AGUIAssistantMessage,
)
from ag_ui.core import (
    Message as AGUIMessage,
)
from ag_ui.core import (
    UserMessage as AGUIUserMessage,
)

from app.conversations.models import Message


class ConversationAgUiMapper:
    def to_agui(
        self,
        message: Message,
    ) -> AGUIUserMessage | AGUIAssistantMessage:
        if message.role == "user":
            return AGUIUserMessage(
                id=str(message.id),
                content=message.content,
                metadata={
                    "conversationId": str(message.conversation_id),
                    "createdAt": message.created_at.isoformat(),
                },
            )

        return AGUIAssistantMessage(
            id=str(message.id),
            content=message.content,
            metadata={
                "conversationId": str(message.conversation_id),
                "createdAt": message.created_at.isoformat(),
            },
        )

    def to_run_messages(
        self,
        history: Sequence[Message],
        *,
        current_content: str,
        current_message_id: uuid.UUID,
    ) -> list[AGUIMessage]:
        return [
            *(self.to_agui(message) for message in history),
            AGUIUserMessage(
                id=str(current_message_id),
                content=current_content,
            ),
        ]

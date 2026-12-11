import uuid
from dataclasses import dataclass

from langchain_core.language_models.chat_models import BaseChatModel

DEFAULT_SYSTEM_PROMPT = (
    "You are a thoughtful travel concierge. Use the conversation history to give "
    "specific, practical destination advice. Ask a concise follow-up question when "
    "an important preference or constraint is still unclear."
)


@dataclass(frozen=True, slots=True)
class ConciergeContext:
    chat_model: BaseChatModel
    user_id: uuid.UUID
    assistant_message_id: uuid.UUID | None = None
    system_prompt: str = DEFAULT_SYSTEM_PROMPT

    def __post_init__(self) -> None:
        if not self.system_prompt.strip():
            raise ValueError("system_prompt must be a non-empty string")

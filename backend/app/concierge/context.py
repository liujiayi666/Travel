import uuid
from dataclasses import dataclass
from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.tools import BaseTool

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
    memory_extraction_enabled: bool = True
    memory_retrieval_enabled: bool = True
    context_compression_enabled: bool = True
    context_max_messages: int = 20
    context_keep_messages: int = 8
    structured_output_method: Literal[
        "json_schema",
        "function_calling",
    ] = "json_schema"
    structured_output_strict: bool | None = None
    tools: tuple[BaseTool, ...] = ()
    system_prompt: str = DEFAULT_SYSTEM_PROMPT

    def __post_init__(self) -> None:
        if not self.system_prompt.strip():
            raise ValueError("system_prompt must be a non-empty string")
        if self.context_keep_messages < 2:
            raise ValueError("context_keep_messages must be at least 2")
        if self.context_max_messages <= self.context_keep_messages:
            raise ValueError("context_max_messages must be greater than context_keep_messages")

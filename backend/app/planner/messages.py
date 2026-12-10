from collections.abc import Sequence

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage

from app.conversations.models import Message
from app.llm.contracts import LlmMessage


def bound_langchain_history(
    history: Sequence[LlmMessage],
    *,
    max_chars: int,
) -> tuple[BaseMessage, ...]:
    if max_chars < 0:
        raise ValueError("max_chars must not be negative")

    remaining = max_chars
    selected: list[LlmMessage] = []

    for message in reversed(history):
        message_cost = len(message.content)
        if message_cost > remaining:
            break
        selected.append(message)
        remaining -= message_cost

    selected.reverse()
    return tuple(
        AIMessage(content=message.content)
        if message.role == "assistant"
        else HumanMessage(content=message.content)
        for message in selected
    )


def bound_conversation_messages(
    history: Sequence[Message],
    *,
    max_chars: int,
) -> tuple[BaseMessage, ...]:
    if max_chars < 0:
        raise ValueError("max_chars must not be negative")

    remaining = max_chars
    selected: list[Message] = []

    for message in reversed(history):
        message_cost = len(message.content)
        if message_cost > remaining:
            break
        selected.append(message)
        remaining -= message_cost

    selected.reverse()
    return tuple(
        (
            AIMessage(content=message.content, id=str(message.id))
            if message.role == "assistant"
            else HumanMessage(content=message.content, id=str(message.id))
        )
        for message in selected
    )

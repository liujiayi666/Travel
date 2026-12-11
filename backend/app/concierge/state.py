from typing import Annotated, NotRequired, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

from app.concierge.memory import MemoryContext


class ConciergeState(TypedDict):
    """
    Represents the state of the concierge service.
    """

    messages: Annotated[list[BaseMessage], add_messages]
    last_persisted_message_id: NotRequired[str | None]
    memory_context: NotRequired[MemoryContext]

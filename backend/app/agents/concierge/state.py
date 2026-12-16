from typing import Annotated, Literal, NotRequired, TypedDict

from langchain_core.messages import BaseMessage
from langgraph.graph.message import add_messages

from app.agents.concierge.planner_adapter import BudgetDecision, PlannerOutcome
from app.memory import MemoryContext

TurnRoute = Literal["respond", "plan"]


class ConciergeState(TypedDict):
    """
    Represents the state of the concierge service.
    """

    messages: Annotated[list[BaseMessage], add_messages]
    last_persisted_message_id: NotRequired[str | None]
    memory_context: NotRequired[MemoryContext]
    route: NotRequired[TurnRoute]
    planner_outcome: NotRequired[PlannerOutcome | None]
    budget_resolution: NotRequired[BudgetDecision | None]
    budget_resolution_attempts: NotRequired[int]

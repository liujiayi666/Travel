from langgraph.graph import END, START, StateGraph

from app.concierge.context import ConciergeContext
from app.concierge.nodes import respond
from app.concierge.state import ConciergeState


def build_concierge_graph(*, checkpointer=None, store=None):

    builder = StateGraph[ConciergeState, ConciergeContext](ConciergeState)

    builder.add_node("respond", respond)

    builder.add_edge(START, "respond")
    builder.add_edge("respond", END)

    return builder.compile(checkpointer=checkpointer, store=store)

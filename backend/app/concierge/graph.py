from langgraph.graph import END, START, StateGraph

from app.concierge.context import ConciergeContext
from app.concierge.nodes import extract_memory, respond, retrieve_memory
from app.concierge.state import ConciergeState


def build_concierge_graph(*, checkpointer=None, store=None):

    builder = StateGraph[ConciergeState, ConciergeContext](ConciergeState)
    builder.add_node("extract_memory", extract_memory)
    builder.add_node("respond", respond)
    builder.add_node("retrieve_memory", retrieve_memory)

    builder.add_edge(START, "extract_memory")
    builder.add_edge("extract_memory", "retrieve_memory")
    builder.add_edge("retrieve_memory", "respond")
    builder.add_edge("respond", END)

    return builder.compile(checkpointer=checkpointer, store=store)


concierge_graph = build_concierge_graph()

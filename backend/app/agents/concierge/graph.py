from langgraph.graph import END, START, StateGraph

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.nodes import extract_memory, respond, retrieve_memory
from app.agents.concierge.planning import (
    analyze_turn,
    invoke_planner,
    present_planner_result,
    reset_turn,
    resolve_budget_conflict,
    route_after_analysis,
)
from app.agents.concierge.state import ConciergeState


def build_concierge_graph(*, checkpointer=None, store=None):

    builder = StateGraph[ConciergeState, ConciergeContext](ConciergeState)
    builder.add_node("extract_memory", extract_memory)
    builder.add_node("respond", respond)
    builder.add_node("retrieve_memory", retrieve_memory)
    builder.add_node("analyze_turn", analyze_turn)
    builder.add_node("invoke_planner", invoke_planner)
    builder.add_node(
        "present_planner_result",
        present_planner_result,
    )
    builder.add_node("reset_turn", reset_turn)
    builder.add_node(
        "resolve_budget_conflict",
        resolve_budget_conflict,
    )

    builder.add_edge(START, "reset_turn")
    builder.add_edge("reset_turn", "extract_memory")
    builder.add_edge("extract_memory", "retrieve_memory")
    builder.add_edge("retrieve_memory", "analyze_turn")
    builder.add_conditional_edges(
        "analyze_turn",
        route_after_analysis,
        {
            "respond": "respond",
            "plan": "invoke_planner",
        },
    )

    builder.add_edge("respond", END)
    builder.add_edge("present_planner_result", END)

    return builder.compile(checkpointer=checkpointer, store=store)


concierge_graph = build_concierge_graph()

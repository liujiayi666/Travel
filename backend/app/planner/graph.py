from langgraph.graph import END, START, StateGraph

from app.planner.context import PlannerContext
from app.planner.light_nodes import (
    analyze_request,
    compress_context,
    finalize,
    generate_itinerary,
    route_after_analysis,
    route_after_request_validation,
    validate_plan,
    validate_request,
)
from app.planner.state import TravelState


def build_travel_planner_graph(*, checkpointer=None, store=None):
    builder = StateGraph[TravelState, PlannerContext](TravelState)
    builder.add_node("compress_context", compress_context)
    builder.add_node("analyze_request", analyze_request)
    builder.add_node("validate_request", validate_request)
    builder.add_node("generate_itinerary", generate_itinerary)
    builder.add_node("validate_plan", validate_plan)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "compress_context")
    builder.add_edge("compress_context", "analyze_request")
    builder.add_conditional_edges(
        "analyze_request",
        route_after_analysis,
        {"validate_request": "validate_request", "finalize": "finalize"},
    )
    builder.add_conditional_edges(
        "validate_request",
        route_after_request_validation,
        {"finalize": "finalize", "generate_itinerary": "generate_itinerary"},
    )
    builder.add_edge("generate_itinerary", "validate_plan")
    builder.add_edge("validate_plan", "finalize")
    builder.add_edge("finalize", END)
    return builder.compile(checkpointer=checkpointer, store=store)


# LangGraph Studio uses this in-memory compilation; the API lifespan compiles
# the same graph definition with PostgreSQL checkpointer and store.
travel_planner_graph = build_travel_planner_graph()

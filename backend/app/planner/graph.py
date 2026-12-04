from langgraph.graph import END, START, StateGraph

from app.planner.context import PlannerContext
from app.planner.nodes import (
    analyze_requirements,
    finalize,
    generate_itinerary,
    route_after_requirements,
    validate_requirements,
)
from app.planner.state import TravelState


def build_travel_planner_graph():
    builder = StateGraph[TravelState, PlannerContext](TravelState)
    builder.add_node("analyze_requirements", analyze_requirements)
    builder.add_node("validate_requirements", validate_requirements)
    builder.add_node("generate_itinerary", generate_itinerary)
    builder.add_node("finalize", finalize)

    builder.add_edge(START, "analyze_requirements")
    builder.add_edge("analyze_requirements", "validate_requirements")
    builder.add_conditional_edges(
        "validate_requirements",
        route_after_requirements,
        {
            "needs_clarification": "finalize",
            "request_ready": "generate_itinerary",
        },
    )
    builder.add_edge("generate_itinerary", END)
    builder.add_edge("finalize", END)

    return builder.compile()


travel_planner_graph = build_travel_planner_graph()

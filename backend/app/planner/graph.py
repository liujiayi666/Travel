from langgraph.graph import END, START, StateGraph

from app.planner.context import PlannerContext
from app.planner.nodes import analyze_requirements, validate_requirements
from app.planner.state import TravelState


def build_travel_planner_graph():
    builder = StateGraph[TravelState, PlannerContext](TravelState)
    builder.add_node("analyze_requirements", analyze_requirements)
    builder.add_node("validate_requirements", validate_requirements)
    builder.add_edge(START, "analyze_requirements")
    builder.add_edge("analyze_requirements", "validate_requirements")
    builder.add_edge("validate_requirements", END)
    return builder.compile()


travel_planner_graph = build_travel_planner_graph()

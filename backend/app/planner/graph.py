from langgraph.graph import END, START, StateGraph

from app.planner.context import PlannerContext
from app.planner.nodes import analyze_requirements
from app.planner.state import TravelState


def build_travel_planner_graph():
    builder = StateGraph(
        TravelState,
        context_schema=PlannerContext,
    )
    builder.add_node("analyze_requirements", analyze_requirements)
    builder.add_edge(START, "analyze_requirements")
    builder.add_edge("analyze_requirements", END)
    return builder.compile()


travel_planner_graph = build_travel_planner_graph()

from langgraph.graph import END, START, StateGraph

from app.planner.context import PlannerContext
from app.planner.nodes import (
    advance_day,
    analyze_requirements,
    assemble_itinerary,
    finalize,
    finalize_with_warnings,
    plan_day,
    prepare_plan_repair,
    route_after_day_advance,
    route_after_day_validation,
    route_after_plan_day,
    route_after_plan_validation,
    route_after_requirements,
    validate_day,
    validate_plan,
    validate_requirements,
)
from app.planner.state import TravelState


def build_travel_planner_graph():
    builder = StateGraph[TravelState, PlannerContext](TravelState)
    builder.add_node("analyze_requirements", analyze_requirements)
    builder.add_node("validate_requirements", validate_requirements)
    builder.add_node("plan_day", plan_day)
    builder.add_node("validate_day", validate_day)
    builder.add_node("advance_day", advance_day)
    builder.add_node("assemble_itinerary", assemble_itinerary)
    builder.add_node("validate_plan", validate_plan)
    builder.add_node("prepare_plan_repair", prepare_plan_repair)
    builder.add_node("finalize", finalize)
    builder.add_node("finalize_with_warnings", finalize_with_warnings)

    builder.add_edge(START, "analyze_requirements")
    builder.add_edge("analyze_requirements", "validate_requirements")
    builder.add_conditional_edges(
        "validate_requirements",
        route_after_requirements,
        {
            "needs_clarification": "finalize",
            "request_ready": "plan_day",
        },
    )

    builder.add_conditional_edges(
        "plan_day",
        route_after_plan_day,
        {
            "validate_day": "validate_day",
            "plan_day": "plan_day",
            "finalize_with_warnings": "finalize_with_warnings",
        },
    )
    builder.add_conditional_edges(
        "validate_day",
        route_after_day_validation,
        {
            "advance_day": "advance_day",
            "plan_day": "plan_day",
            "finalize_with_warnings": "finalize_with_warnings",
        },
    )
    builder.add_conditional_edges(
        "advance_day",
        route_after_day_advance,
        {
            "plan_day": "plan_day",
            "assemble_itinerary": "assemble_itinerary",
        },
    )

    builder.add_edge("assemble_itinerary", "validate_plan")
    builder.add_conditional_edges(
        "validate_plan",
        route_after_plan_validation,
        {
            "finalize": "finalize",
            "prepare_plan_repair": "prepare_plan_repair",
            "finalize_with_warnings": "finalize_with_warnings",
        },
    )
    builder.add_edge("prepare_plan_repair", "plan_day")
    builder.add_edge("finalize", END)
    builder.add_edge("finalize_with_warnings", END)

    return builder.compile()


travel_planner_graph = build_travel_planner_graph()

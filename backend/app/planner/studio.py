from datetime import datetime
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph
from langgraph.runtime import Runtime

from app.agent.trace import AgentRunTrace
from app.core.config import settings
from app.llm.dependencies import create_llm_runtime
from app.llm.errors import LlmNotConfiguredError
from app.planner.context import PlannerContext
from app.planner.nodes import analyze_requirements
from app.planner.state import TravelState


async def studio_analyze_requirements(state: TravelState) -> dict[str, object]:
    llm_runtime = create_llm_runtime()
    if llm_runtime is None:
        raise LlmNotConfiguredError(
            "The configured LLM provider has no API key for LangGraph Studio."
        )

    zone = ZoneInfo(settings.app_timezone)
    context = PlannerContext(
        provider=llm_runtime.provider,
        current_time=datetime.now(zone),
        timezone=settings.app_timezone,
        trace=AgentRunTrace(),
    )

    try:
        return await analyze_requirements(
            state,
            Runtime(context=context),
        )
    finally:
        await llm_runtime.client.close()


def build_studio_graph():
    builder = StateGraph(TravelState)
    builder.add_node("analyze_requirements", studio_analyze_requirements)
    builder.add_edge(START, "analyze_requirements")
    builder.add_edge("analyze_requirements", END)
    return builder.compile()


studio_travel_planner_graph = build_studio_graph()

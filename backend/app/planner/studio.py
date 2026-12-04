from datetime import datetime
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph

from app.agent.trace import AgentRunTrace
from app.core.config import settings
from app.llm.dependencies import create_llm_runtime
from app.llm.errors import LlmNotConfiguredError
from app.planner.config import planner_settings
from app.planner.context import PlannerContext
from app.planner.graph import travel_planner_graph
from app.planner.state import TravelState


async def execute_travel_planner(state: TravelState) -> dict[str, object]:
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
        planner_settings=planner_settings,
    )

    try:
        return await travel_planner_graph.ainvoke(
            state,
            context=context,
        )
    finally:
        await llm_runtime.client.close()


def build_studio_graph():
    builder = StateGraph(TravelState)
    builder.add_node("run_travel_planner", execute_travel_planner)
    builder.add_edge(START, "run_travel_planner")
    builder.add_edge("run_travel_planner", END)
    return builder.compile()


studio_travel_planner_runner = build_studio_graph()

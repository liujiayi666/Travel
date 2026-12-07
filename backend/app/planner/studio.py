from datetime import datetime
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph

from app.agent.trace import AgentRunTrace
from app.core.config import settings
from app.llm.dependencies import create_llm_runtime
from app.llm.errors import LlmNotConfiguredError
from app.llm.runtime_config import log_resolved_llm_config, resolve_llm_config
from app.planner.config import planner_settings
from app.planner.context import PlannerContext
from app.planner.graph import travel_planner_graph
from app.planner.state import TravelState

studio_llm_config = resolve_llm_config()
log_resolved_llm_config(studio_llm_config, service="studio")
if studio_llm_config is not None:
    planner_settings.validate_provider_output_limit(
        studio_llm_config.max_output_tokens,
    )


async def execute_travel_planner(state: TravelState) -> dict[str, object]:
    llm_runtime = create_llm_runtime(service="studio", log_config=False)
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
        max_total_tokens=settings.agent_max_total_tokens,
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

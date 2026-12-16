import uuid
from datetime import datetime
from zoneinfo import ZoneInfo

from langgraph.graph import END, START, StateGraph

from app.agents.planner.config import planner_settings
from app.agents.planner.context import PlannerContext
from app.agents.planner.graph import travel_planner_graph
from app.agents.planner.state import TravelState
from app.agents.trace import AgentRunTrace
from app.core.config import settings
from app.core.langsmith import configure_langsmith
from app.llm_langchain.errors import LangChainNotConfiguredError
from app.llm_langchain.factory import create_chat_runtime


async def execute_travel_planner(state: TravelState) -> dict[str, object]:
    langsmith_runtime = configure_langsmith(settings)
    chat_runtime = None

    try:
        chat_runtime = await create_chat_runtime()
        if chat_runtime is None:
            raise LangChainNotConfiguredError(
                "The configured LLM provider has no API key for LangGraph Studio."
            )

        planner_settings.validate_provider_output_limit(chat_runtime.max_output_tokens)
        zone = ZoneInfo(settings.app_timezone)
        context = PlannerContext(
            chat_model=chat_runtime.model,
            langchain_provider=chat_runtime.provider,
            current_time=datetime.now(zone),
            timezone=settings.app_timezone,
            trace=AgentRunTrace(),
            planner_settings=planner_settings,
            user_id=uuid.UUID(int=0),
            max_output_tokens=chat_runtime.max_output_tokens,
            max_context_chars=settings.chat_context_max_chars,
            max_total_tokens=settings.agent_max_total_tokens,
        )
        return await travel_planner_graph.ainvoke(
            state,
            config={
                "run_name": "travel-planner-studio",
                "tags": ["travel-planner", "studio"],
            },
            context=context,
        )
    finally:
        if chat_runtime is not None:
            await chat_runtime.aclose()
        await langsmith_runtime.aclose()


def build_studio_graph():
    builder = StateGraph(TravelState)
    builder.add_node("run_travel_planner", execute_travel_planner)
    builder.add_edge(START, "run_travel_planner")
    builder.add_edge("run_travel_planner", END)
    return builder.compile()


studio_travel_planner_runner = build_studio_graph()

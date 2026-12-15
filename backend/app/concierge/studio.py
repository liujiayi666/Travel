import uuid
from datetime import datetime
from typing import NotRequired, TypedDict, cast
from zoneinfo import ZoneInfo

from langchain_core.messages import BaseMessage
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore

from app.concierge.context import ConciergeContext
from app.concierge.graph import build_concierge_graph
from app.concierge.state import ConciergeState
from app.core.config import settings
from app.core.langsmith import configure_langsmith
from app.llm_langchain.errors import LangChainNotConfiguredError
from app.llm_langchain.factory import (
    create_chat_runtime,
    structured_output_config,
)
from app.tools.dependencies import create_travel_tool_runtime
from app.tools.registry import CONCIERGE_TOOLS

studio_store = InMemoryStore()
studio_concierge_graph = build_concierge_graph(store=studio_store)


class StudioConciergeState(TypedDict):
    messages: list[BaseMessage]
    last_persisted_message_id: NotRequired[str | None]


async def execute_concierge(
    state: StudioConciergeState,
) -> StudioConciergeState:
    langsmith_runtime = configure_langsmith(settings)
    chat_runtime = None
    tool_runtime = None
    try:
        chat_runtime = await create_chat_runtime()
        if chat_runtime is None:
            raise LangChainNotConfiguredError(
                "The configured LLM provider has no API key for LangGraph Studio."
            )
        tool_runtime = await create_travel_tool_runtime()
        places_provider = tool_runtime.places_provider
        weather_provider = tool_runtime.weather_provider

        structured_output = structured_output_config(chat_runtime.provider)
        context = ConciergeContext(
            chat_model=chat_runtime.model,
            user_id=uuid.UUID(int=0),
            current_time=datetime.now(ZoneInfo(settings.app_timezone)),
            timezone=settings.app_timezone,
            memory_extraction_enabled=True,
            structured_output_method=structured_output.method,
            structured_output_strict=structured_output.strict,
            tools=(
                *CONCIERGE_TOOLS,
                *tool_runtime.mcp_tools,
            ),
            places_provider=places_provider,
            weather_provider=weather_provider,
        )

        graph_input: ConciergeState = {
            "messages": state["messages"],
        }
        if (last_persisted_message_id := state.get("last_persisted_message_id")) is not None:
            graph_input["last_persisted_message_id"] = last_persisted_message_id

        result = await studio_concierge_graph.ainvoke(
            graph_input,
            config={
                "run_name": "travel-concierge-studio",
                "tags": ["travel-concierge", "studio"],
            },
            context=context,
        )
        return cast(StudioConciergeState, result)
    finally:
        if tool_runtime is not None:
            await tool_runtime.http_client.aclose()
        if chat_runtime is not None:
            await chat_runtime.aclose()
        await langsmith_runtime.aclose()


def build_studio_graph():
    builder = StateGraph(StudioConciergeState)
    builder.add_node("run_concierge", execute_concierge)
    builder.add_edge(START, "run_concierge")
    builder.add_edge("run_concierge", END)
    return builder.compile()


studio_concierge_runner = build_studio_graph()

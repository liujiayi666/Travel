import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import NotRequired, TypedDict, cast
from zoneinfo import ZoneInfo

from langchain_core.messages import BaseMessage
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.store.memory import InMemoryStore
from langgraph.types import (
    Command,
    interrupt,
)
from langgraph.types import (
    Interrupt as LangGraphInterrupt,
)

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.graph import build_concierge_graph
from app.agents.concierge.planner_adapter import (
    LangGraphPlannerRunner,
    get_concierge_planner_graph,
)
from app.agents.concierge.state import ConciergeState
from app.agents.planner.config import planner_settings
from app.agents.trace import AgentRunTrace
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
studio_checkpointer = InMemorySaver()


class StudioConciergeState(TypedDict):
    messages: list[BaseMessage]
    last_persisted_message_id: NotRequired[str | None]


def _single_interrupt(
    interrupts: Sequence[LangGraphInterrupt],
) -> LangGraphInterrupt:
    if len(interrupts) != 1:
        raise RuntimeError("Studio test graph supports exactly one active interrupt")
    return interrupts[0]


def _inner_config(
    config: RunnableConfig,
) -> RunnableConfig:
    configurable = config.get("configurable") or {}
    outer_thread_id = configurable.get("thread_id")
    thread_id = str(outer_thread_id or "default")

    return {
        "configurable": {
            "thread_id": f"studio-concierge:{thread_id}",
        },
        "run_name": "travel-concierge-studio-inner",
        "tags": ["travel-concierge", "studio"],
    }


async def _invoke_inner_graph(
    *,
    graph,
    graph_input: ConciergeState,
    inner_config: RunnableConfig,
    context: ConciergeContext,
) -> StudioConciergeState:
    snapshot = await graph.aget_state(
        inner_config,
    )

    if snapshot.interrupts:
        active = _single_interrupt(snapshot.interrupts)
        resume_value = interrupt(
            active.value,
            response_schema=active.response_schema,
        )
        result = await graph.ainvoke(
            Command(resume=resume_value),
            config=inner_config,
            context=context,
        )
        return cast(StudioConciergeState, result)

    result = await graph.ainvoke(
        graph_input,
        config=inner_config,
        context=context,
    )
    result_data = cast(dict[str, object], result)
    raw_interrupts = result_data.get("__interrupt__", ())
    interrupts = tuple(
        cast(
            Sequence[LangGraphInterrupt],
            raw_interrupts,
        )
    )

    if not interrupts:
        return cast(StudioConciergeState, result)

    active = _single_interrupt(interrupts)
    resume_value = interrupt(
        active.value,
        response_schema=active.response_schema,
    )
    result = await graph.ainvoke(
        Command(resume=resume_value),
        config=inner_config,
        context=context,
    )
    return cast(StudioConciergeState, result)


async def execute_concierge(
    state: StudioConciergeState,
    config: RunnableConfig,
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
        structured_output = structured_output_config(
            chat_runtime.provider,
        )

        user_id = uuid.UUID(int=0)
        current_time = datetime.now(
            ZoneInfo(settings.app_timezone),
        )
        trace = AgentRunTrace()

        planner_runner = LangGraphPlannerRunner(
            graph=get_concierge_planner_graph(),
            chat_model=chat_runtime.model,
            langchain_provider=chat_runtime.provider,
            current_time=current_time,
            timezone=settings.app_timezone,
            trace=trace,
            user_id=user_id,
            planner_settings=planner_settings,
            max_context_chars=settings.chat_context_max_chars,
            max_output_tokens=chat_runtime.max_output_tokens,
            max_total_tokens=settings.agent_max_total_tokens,
        )

        context = ConciergeContext(
            chat_model=chat_runtime.model,
            user_id=user_id,
            current_time=current_time,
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
            planner_runner=planner_runner,
            max_budget_conflict_resolutions=1,
        )
        inner_graph = build_concierge_graph(
            checkpointer=studio_checkpointer,
            store=studio_store,
        )

        graph_input: ConciergeState = {
            "messages": state["messages"],
        }
        last_persisted_message_id = state.get("last_persisted_message_id")
        if last_persisted_message_id is not None:
            graph_input["last_persisted_message_id"] = last_persisted_message_id

        return await _invoke_inner_graph(
            graph=inner_graph,
            graph_input=graph_input,
            inner_config=_inner_config(config),
            context=context,
        )
    finally:
        if tool_runtime is not None:
            await tool_runtime.http_client.aclose()
        if chat_runtime is not None:
            await chat_runtime.aclose()
        await langsmith_runtime.aclose()


def build_studio_graph(
    *,
    checkpointer=None,
):
    builder = StateGraph(StudioConciergeState)
    builder.add_node("run_concierge", execute_concierge)
    builder.add_edge(START, "run_concierge")
    builder.add_edge("run_concierge", END)
    return builder.compile(
        checkpointer=checkpointer,
    )


studio_concierge_runner = build_studio_graph()

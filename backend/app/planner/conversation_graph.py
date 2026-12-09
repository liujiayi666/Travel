from typing import Annotated, TypedDict

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AnyMessage, SystemMessage
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages

from app.llm_langchain.results import translate_provider_errors

PLANNER_CHAT_SYSTEM_PROMPT = (
    "You are Travel Copilot, a concise travel planning assistant. "
    "Answer the latest user message while using earlier conversation messages "
    "as context. Do not claim live prices, weather, availability, or bookings "
    "that were not provided."
)


class PlannerChatState(TypedDict):
    messages: Annotated[list[AnyMessage], add_messages]


# test graph -- demo
def build_planner_chat_graph(chat_model: BaseChatModel):
    async def call_llm(
        state: PlannerChatState,
    ) -> dict[str, list[AnyMessage]]:
        with translate_provider_errors():
            response = await chat_model.ainvoke(
                [
                    SystemMessage(content=PLANNER_CHAT_SYSTEM_PROMPT),
                    *state["messages"],
                ]
            )

        return {"messages": [response]}

    builder = StateGraph(PlannerChatState)
    builder.add_node("llm", call_llm)
    builder.add_edge(START, "llm")
    builder.add_edge("llm", END)

    return builder.compile(checkpointer=InMemorySaver())

from ag_ui_langgraph import LangGraphAgent
from fastapi import Request

from app.llm_langchain.errors import LangChainNotConfiguredError


def get_planner_chat_agent(request: Request) -> LangGraphAgent:
    agent = getattr(request.app.state, "planner_chat_agent", None)

    if not isinstance(agent, LangGraphAgent):
        raise LangChainNotConfiguredError()

    return agent

from fastapi import Request

from app.llm_langchain.errors import LangChainNotConfiguredError
from app.llm_langchain.factory import ChatRuntime


def get_chat_runtime(request: Request) -> ChatRuntime:
    runtime = getattr(request.app.state, "langchain_runtime", None)
    if runtime is None:
        raise LangChainNotConfiguredError()

    return runtime

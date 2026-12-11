from collections.abc import Sequence
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable
from langchain_core.tools import BaseTool, tool
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore
from pydantic import Field

from app.concierge.context import ConciergeContext
from app.concierge.nodes import respond
from app.concierge.state import ConciergeState
from tests.concierge.test_graph import DEFAULT_USER_ID


class ToolCallingChatModel(BaseChatModel):
    bound_tools: list[str] = Field(default_factory=list)

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Any | BaseTool],
        **kwargs: Any,
    ) -> Runnable:
        del kwargs
        self.bound_tools = [
            item.name if isinstance(item, BaseTool) else str(item) for item in tools
        ]
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        del stop, run_manager, kwargs

        if any(isinstance(message, ToolMessage) for message in messages):
            message = AIMessage(
                content="根据工具结果，推荐九州。",
            )
        else:
            message = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call-1",
                        "name": "lookup_destination",
                        "args": {"destination": "九州"},
                        "type": "tool_call",
                    }
                ],
            )
        return ChatResult(
            generations=[ChatGeneration(message=message)],
        )

    @property
    def _llm_type(self) -> str:
        return "tool-calling-chat-model"


@tool
async def lookup_destination(destination: str) -> str:
    """Return a deterministic destination note for the requested destination."""
    return f"{destination}: 适合自然风光和温泉。"


def make_context(model: ToolCallingChatModel) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        tools=(lookup_destination,),
    )


@pytest.mark.anyio
async def test_respond_executes_registered_tool_and_returns_final_answer() -> None:
    model = ToolCallingChatModel()
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="九州适合自然风光吗？"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=make_context(model), store=InMemoryStore()),
    )

    assert model.bound_tools == ["lookup_destination"]
    messages = update["messages"]
    tool_messages = [message for message in messages if isinstance(message, ToolMessage)]
    assert tool_messages == [
        ToolMessage(
            content="九州: 适合自然风光和温泉。",
            tool_call_id="call-1",
            name="lookup_destination",
        )
    ]
    assert messages[-1].content == "根据工具结果，推荐九州。"


@pytest.mark.anyio
async def test_respond_without_tools_skips_tool_execution() -> None:
    model = ToolCallingChatModel()
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        tools=(),
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="你好"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
    )

    assert not any(isinstance(message, ToolMessage) for message in update["messages"])

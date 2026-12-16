from collections.abc import Sequence
from typing import Any, Literal

import pytest
from langchain.agents.middleware.tool_call_limit import ToolCallLimitExceededError
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, ToolMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from langchain_core.tools import BaseTool, tool
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore
from pydantic import Field

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.planning import TurnRouteDecision
from app.agents.concierge.state import ConciergeState
from app.tools.budget import estimate_trip_budget
from app.tools.errors import (
    RECOVERABLE_TOOL_ERROR_MESSAGE,
    RecoverableToolError,
)
from tests.concierge.support import invoke_respond_agent as respond
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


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


class ScriptedToolCallingChatModel(BaseChatModel):
    tool_name: str
    tool_args: dict[str, Any] = Field(default_factory=dict)
    final_text: str
    bound_tools: list[str] = Field(default_factory=list)
    call_count: int = 0
    route_decision: Literal["respond", "plan"] = "respond"

    def with_structured_output(
        self,
        schema,
        **kwargs: Any,
    ) -> Runnable:
        del kwargs
        if schema is not TurnRouteDecision:
            raise NotImplementedError(
                f"ScriptedToolCallingChatModel does not support schema {schema!r}"
            )

        async def invoke(
            messages: list[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del messages, invoke_kwargs
            return {
                "raw": AIMessage(content=""),
                "parsed": TurnRouteDecision(route=self.route_decision),
                "parsing_error": None,
            }

        return RunnableLambda(invoke)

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
        self.call_count += 1

        if any(isinstance(message, ToolMessage) for message in messages):
            message = AIMessage(content=self.final_text)
        else:
            message = AIMessage(
                content="",
                tool_calls=[
                    {
                        "id": "call-1",
                        "name": self.tool_name,
                        "args": self.tool_args,
                        "type": "tool_call",
                    }
                ],
            )

        return ChatResult(
            generations=[ChatGeneration(message=message)],
        )

    @property
    def _llm_type(self) -> str:
        return "scripted-tool-calling-chat-model"


class EndlessToolCallingChatModel(BaseChatModel):
    call_count: int = 0

    def bind_tools(
        self,
        tools: Sequence[dict[str, Any] | type | Any | BaseTool],
        **kwargs: Any,
    ) -> Runnable:
        del tools, kwargs
        return self

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        del messages, stop, run_manager, kwargs
        self.call_count += 1
        message = AIMessage(
            content="",
            tool_calls=[
                {
                    "id": f"call-{self.call_count}",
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
        return "endless-tool-calling-chat-model"


@tool
async def lookup_destination(destination: str) -> str:
    """Return a deterministic destination note for the requested destination."""
    return f"{destination}: 适合自然风光和温泉。"


@tool
async def broken_destination_lookup(destination: str) -> str:
    """Simulate an unexpected destination lookup failure."""
    del destination
    raise RuntimeError("secret internal provider detail")


@tool
async def recoverable_destination_lookup(destination: str) -> str:
    """Simulate an expected travel-data availability failure."""
    del destination
    raise RecoverableToolError("secret upstream detail")


def make_counting_destination_lookup(executions: list[str]) -> BaseTool:
    @tool
    async def lookup_destination(destination: str) -> str:
        """Return a destination note while recording execution."""
        executions.append(destination)
        return f"{destination}: 适合自然风光和温泉。"

    return lookup_destination


def make_context(model: ToolCallingChatModel) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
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
        tools=(lookup_destination,),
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
    model = RecordingChatModel()
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="你好"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(),
    )

    assert not any(isinstance(message, ToolMessage) for message in update["messages"])


@pytest.mark.anyio
async def test_invalid_tool_arguments_are_returned_to_model_as_tool_message() -> None:
    model = ScriptedToolCallingChatModel(
        tool_name="estimate_trip_budget",
        tool_args={
            "days": 0,
            "travelers": 2,
            "daily_budget_per_person": 1000,
        },
        final_text="预算天数必须是 1 到 30 天。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="帮我算一下预算。"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(estimate_trip_budget,),
    )

    tool_messages = [message for message in update["messages"] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].status == "error"
    assert "days" in str(tool_messages[0].content)
    assert "greater than or equal to 1" in str(tool_messages[0].content)
    assert update["messages"][-1].content == "预算天数必须是 1 到 30 天。"
    assert model.call_count == 2


@pytest.mark.anyio
async def test_unexpected_tool_exception_fails_closed_without_second_model_call() -> None:
    model = ScriptedToolCallingChatModel(
        tool_name="broken_destination_lookup",
        tool_args={"destination": "九州"},
        final_text="不应生成的回答。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="查一下九州。"),
        ]
    }

    with pytest.raises(RuntimeError, match="secret internal provider detail"):
        await respond(
            state,
            Runtime(context=context, store=InMemoryStore()),
            tools=(broken_destination_lookup,),
        )

    assert model.call_count == 1


@pytest.mark.anyio
async def test_recoverable_tool_error_is_sanitized_and_returned_to_model() -> None:
    model = ScriptedToolCallingChatModel(
        tool_name="recoverable_destination_lookup",
        tool_args={"destination": "九州"},
        final_text="目的地资料暂时不可用，请稍后再试。",
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="查一下九州。"),
        ]
    }

    update = await respond(
        state,
        Runtime(context=context, store=InMemoryStore()),
        tools=(recoverable_destination_lookup,),
    )

    tool_messages = [message for message in update["messages"] if isinstance(message, ToolMessage)]
    assert len(tool_messages) == 1
    assert tool_messages[0].status == "error"
    assert tool_messages[0].content == RECOVERABLE_TOOL_ERROR_MESSAGE
    assert "secret upstream detail" not in str(tool_messages[0].content)
    assert update["messages"][-1].content == "目的地资料暂时不可用，请稍后再试。"
    assert model.call_count == 2


@pytest.mark.anyio
async def test_agent_reserves_final_model_call_before_executing_tool() -> None:
    model = EndlessToolCallingChatModel()
    executions: list[str] = []
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        max_agent_model_calls=3,
        max_agent_tool_calls=10,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="持续调用工具。"),
        ]
    }

    with pytest.raises(ToolCallLimitExceededError):
        await respond(
            state,
            Runtime(context=context, store=InMemoryStore()),
            tools=(make_counting_destination_lookup(executions),),
        )

    assert model.call_count == 3
    assert executions == ["九州", "九州"]


@pytest.mark.anyio
async def test_agent_stops_before_exceeding_tool_call_limit() -> None:
    model = EndlessToolCallingChatModel()
    executions: list[str] = []
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=False,
        max_agent_model_calls=10,
        max_agent_tool_calls=2,
    )
    state: ConciergeState = {
        "messages": [
            HumanMessage(id="user-1", content="持续调用工具。"),
        ]
    }

    with pytest.raises(ToolCallLimitExceededError):
        await respond(
            state,
            Runtime(context=context, store=InMemoryStore()),
            tools=(make_counting_destination_lookup(executions),),
        )

    assert model.call_count == 3
    assert executions == ["九州", "九州"]

import uuid
from typing import Any

import pytest
from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.state import ConciergeState
from tests.concierge.support import invoke_respond_agent as respond
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


class CompressionChatModel(RecordingChatModel):
    summary: str = "用户此前喜欢自然风光，预算有限，去过北海道。"
    summary_calls: int = 0

    def _call(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> str:
        del stop, run_manager, kwargs
        self.seen_messages.append(tuple(messages))

        if any("Context Extraction Assistant" in str(message.content) for message in messages):
            self.summary_calls += 1
            return self.summary

        return self.response_text


def make_context(
    model: CompressionChatModel,
    *,
    max_messages: int = 4,
    keep_messages: int = 2,
) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        assistant_message_id=uuid.UUID("4e3ddce4-2aa7-4a45-97a0-a6fa5dc1cd01"),
        memory_extraction_enabled=False,
        memory_retrieval_enabled=False,
        context_compression_enabled=True,
        context_max_messages=max_messages,
        context_keep_messages=keep_messages,
    )


def make_state(count: int) -> ConciergeState:
    return {
        "messages": [
            (
                HumanMessage(id=f"user-{index}", content=f"旅行问题 {index}")
                if index % 2 == 1
                else AIMessage(id=f"assistant-{index}", content=f"旅行回答 {index}")
            )
            for index in range(1, count + 1)
        ]
    }


@pytest.mark.anyio
async def test_respond_uses_summarization_middleware_above_threshold() -> None:
    model = CompressionChatModel()
    state = make_state(6)

    update = await respond(
        state,
        Runtime(context=make_context(model), store=InMemoryStore()),
    )
    messages = update["messages"]

    assert model.summary_calls == 1
    model_input = model.seen_messages[-1]
    summaries = [
        message
        for message in model_input
        if message.additional_kwargs.get("lc_source") == "summarization"
    ]
    assert len(summaries) == 1
    assert model.summary in str(summaries[0].content)
    assert [message.id for message in model_input[-2:]] == [
        "user-5",
        "assistant-6",
    ]
    assert messages[-1].id == "4e3ddce4-2aa7-4a45-97a0-a6fa5dc1cd01"
    assert "旅行问题 1" not in str([message.content for message in model_input])


@pytest.mark.anyio
async def test_respond_keeps_summary_for_the_next_turn() -> None:
    model = CompressionChatModel()
    context = make_context(model)
    first_update = await respond(
        make_state(6),
        Runtime(context=context, store=InMemoryStore()),
    )
    first_messages = first_update["messages"][1:]

    next_state: ConciergeState = {
        "messages": [
            *first_messages,
            HumanMessage(id="user-7", content="那九州怎么安排？"),
        ]
    }
    await respond(
        next_state,
        Runtime(context=context, store=InMemoryStore()),
    )

    normal_call = model.seen_messages[-1]
    assert any(
        message.additional_kwargs.get("lc_source") == "summarization" for message in normal_call
    )
    assert "那九州怎么安排？" in str(normal_call[-1].content)


@pytest.mark.anyio
async def test_respond_skips_summarization_below_threshold() -> None:
    model = CompressionChatModel()
    update = await respond(
        make_state(3),
        Runtime(
            context=make_context(
                model,
                max_messages=6,
                keep_messages=2,
            ),
            store=InMemoryStore(),
        ),
    )

    assert model.summary_calls == 0
    assert all(
        message.additional_kwargs.get("lc_source") != "summarization"
        for message in update["messages"]
    )

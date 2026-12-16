from typing import Any

import pytest
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import RunnableLambda
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore
from pydantic import Field

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.nodes import extract_memory
from app.agents.concierge.state import ConciergeState
from app.memory import (
    TravelFactsPatch,
    TravelHistoryPatch,
    TravelPreferences,
    TravelPreferencesPatch,
    TravelProfile,
    TravelProfilePatch,
    load_travel_profile,
    save_travel_profile,
)
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


class MemoryExtractingChatModel(RecordingChatModel):
    patch: TravelProfilePatch = Field(default_factory=TravelProfilePatch)
    structured_inputs: list[tuple[BaseMessage, ...]] = Field(default_factory=list)
    structured_error: bool = False

    def with_structured_output(
        self,
        schema,
        **kwargs: Any,
    ) -> Any:
        del kwargs

        async def invoke(
            messages: list[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del invoke_kwargs
            self.structured_inputs.append(tuple(messages))
            if self.structured_error:
                raise RuntimeError("structured model failed")

            return {
                "raw": AIMessage(content=""),
                "parsed": self.patch,
                "parsing_error": None,
            }

        assert schema is TravelProfilePatch
        return RunnableLambda(invoke)


def make_context(model: MemoryExtractingChatModel) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=True,
    )


def make_state(
    content: str = "我喜欢自然风光和美食，节奏慢一点。",
) -> ConciergeState:
    return {
        "messages": [
            HumanMessage(
                id="user-memory-1",
                content=content,
            )
        ]
    }


@pytest.mark.anyio
async def test_extract_memory_applies_structured_patch() -> None:
    store = InMemoryStore()
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=TravelProfile(
            preferences=TravelPreferences(pace="balanced"),
        ),
    )
    model = MemoryExtractingChatModel(
        patch=TravelProfilePatch(
            preferences=TravelPreferencesPatch(
                pace="relaxed",
                add_interests=("nature", "food"),
            ),
            facts=TravelFactsPatch(travelers=2),
            history=TravelHistoryPatch(
                add_visited_destinations=("Hokkaido",),
            ),
        )
    )

    result = await extract_memory(
        make_state(),
        Runtime(context=make_context(model), store=store),
    )
    profile = await load_travel_profile(store, user_id=DEFAULT_USER_ID)

    assert result == {}
    assert profile.preferences.pace == "relaxed"
    assert profile.preferences.interests == ("food", "nature")
    assert profile.facts.travelers == 2
    assert profile.history.visited_destinations == ("Hokkaido",)

    extraction_input = model.structured_inputs[0]
    assert extraction_input[0].type == "system"
    assert "durable" in str(extraction_input[0].content).lower()
    assert "我喜欢自然风光和美食，节奏慢一点。" in str(extraction_input[1].content)
    assert "balanced" in str(extraction_input[1].content)


@pytest.mark.anyio
async def test_extract_memory_empty_patch_leaves_profile_unchanged() -> None:
    store = InMemoryStore()
    original = TravelProfile(
        preferences=TravelPreferences(pace="balanced"),
    )
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=original,
    )
    model = MemoryExtractingChatModel()

    await extract_memory(
        make_state("这次想住得安静一点。"),
        Runtime(context=make_context(model), store=store),
    )

    assert await load_travel_profile(store, user_id=DEFAULT_USER_ID) == original


@pytest.mark.anyio
async def test_extract_memory_failure_does_not_block_chat() -> None:
    store = InMemoryStore()
    original = TravelProfile(
        preferences=TravelPreferences(pace="balanced"),
    )
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=original,
    )
    model = MemoryExtractingChatModel(structured_error=True)

    result = await extract_memory(
        make_state(),
        Runtime(context=make_context(model), store=store),
    )

    assert result == {}
    assert await load_travel_profile(store, user_id=DEFAULT_USER_ID) == original


@pytest.mark.anyio
async def test_extract_memory_disabled_skips_model_and_store() -> None:
    store = InMemoryStore()
    model = MemoryExtractingChatModel(
        patch=TravelProfilePatch(
            facts=TravelFactsPatch(travelers=4),
        )
    )
    context = ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_extraction_enabled=False,
    )

    result = await extract_memory(
        make_state(),
        Runtime(context=context, store=store),
    )

    assert result == {}
    assert model.structured_inputs == []
    assert await load_travel_profile(store, user_id=DEFAULT_USER_ID) == TravelProfile()

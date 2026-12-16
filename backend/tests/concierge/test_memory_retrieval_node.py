import json
from typing import Any

import pytest
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables import RunnableLambda
from langgraph.runtime import Runtime
from langgraph.store.memory import InMemoryStore
from pydantic import Field

from app.agents.concierge.context import ConciergeContext
from app.agents.concierge.nodes import retrieve_memory
from app.agents.concierge.state import ConciergeState
from app.memory import (
    MemorySelection,
    TravelFacts,
    TravelHistory,
    TravelPreferences,
    TravelProfile,
    save_travel_profile,
)
from tests.concierge.support import invoke_respond_agent as respond
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel


class MemorySelectingChatModel(RecordingChatModel):
    selection: MemorySelection = Field(default_factory=MemorySelection)
    structured_inputs: list[tuple[BaseMessage, ...]] = Field(default_factory=list)
    structured_error: bool = False

    def with_structured_output(
        self,
        schema,
        **kwargs: Any,
    ) -> Any:
        del kwargs
        assert schema is MemorySelection

        async def invoke(
            messages: list[BaseMessage],
            **invoke_kwargs: Any,
        ) -> dict[str, Any]:
            del invoke_kwargs
            self.structured_inputs.append(tuple(messages))
            if self.structured_error:
                raise RuntimeError("memory selection failed")

            return {
                "raw": AIMessage(content=""),
                "parsed": self.selection,
                "parsing_error": None,
            }

        return RunnableLambda(invoke)


def make_context(
    model: MemorySelectingChatModel,
    *,
    enabled: bool = True,
) -> ConciergeContext:
    return ConciergeContext(
        chat_model=model,
        user_id=DEFAULT_USER_ID,
        memory_retrieval_enabled=enabled,
    )


def make_state(
    content: str = "我们两个人，想找没去过的自然风光目的地。",
) -> ConciergeState:
    return {
        "messages": [
            HumanMessage(
                id="user-retrieval-1",
                content=content,
            )
        ]
    }


async def save_profile(store: InMemoryStore) -> None:
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=TravelProfile(
            preferences=TravelPreferences(
                pace="relaxed",
                interests=("nature",),
            ),
            facts=TravelFacts(
                travelers=2,
                home_city="Shanghai",
            ),
            history=TravelHistory(
                visited_destinations=("Hokkaido",),
            ),
        ),
    )


@pytest.mark.anyio
async def test_retrieve_memory_selects_only_relevant_fields() -> None:
    store = InMemoryStore()
    await save_profile(store)
    model = MemorySelectingChatModel(
        selection=MemorySelection(
            selected_ids=(
                "preference:interests",
                "fact:travelers",
                "history:visited_destinations",
            )
        )
    )

    result = await retrieve_memory(
        make_state(),
        Runtime(context=make_context(model), store=store),
    )

    assert result == {
        "memory_context": {
            "preferences": {
                "interests": ["nature"],
            },
            "facts": {
                "travelers": 2,
            },
            "history": {
                "visited_destinations": ["Hokkaido"],
            },
        }
    }

    model_input = model.structured_inputs[0]
    payload = json.loads(str(model_input[1].content))
    assert payload["latest_user_message"] == ("我们两个人，想找没去过的自然风光目的地。")
    assert {candidate["id"] for candidate in payload["memory_candidates"]} == {
        "preference:pace",
        "preference:interests",
        "fact:travelers",
        "fact:home_city",
        "history:visited_destinations",
    }


@pytest.mark.anyio
async def test_retrieve_memory_ignores_unavailable_candidate_id() -> None:
    store = InMemoryStore()
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=TravelProfile(
            preferences=TravelPreferences(interests=("nature",)),
        ),
    )
    model = MemorySelectingChatModel(
        selection=MemorySelection(
            selected_ids=(
                "fact:home_city",
                "preference:interests",
            )
        )
    )

    result = await retrieve_memory(
        make_state(),
        Runtime(context=make_context(model), store=store),
    )

    assert result["memory_context"]["facts"] == {}
    assert result["memory_context"]["preferences"] == {
        "interests": ["nature"],
    }


@pytest.mark.anyio
async def test_retrieve_memory_skips_model_without_candidates() -> None:
    store = InMemoryStore()
    model = MemorySelectingChatModel()

    result = await retrieve_memory(
        make_state(),
        Runtime(context=make_context(model), store=store),
    )

    assert result["memory_context"] == {
        "preferences": {},
        "facts": {},
        "history": {},
    }
    assert model.structured_inputs == []


@pytest.mark.anyio
async def test_retrieve_memory_failure_returns_empty_context() -> None:
    store = InMemoryStore()
    await save_profile(store)
    model = MemorySelectingChatModel(structured_error=True)

    result = await retrieve_memory(
        make_state(),
        Runtime(context=make_context(model), store=store),
    )

    assert result["memory_context"] == {
        "preferences": {},
        "facts": {},
        "history": {},
    }


@pytest.mark.anyio
async def test_retrieve_memory_disabled_skips_model() -> None:
    store = InMemoryStore()
    await save_profile(store)
    model = MemorySelectingChatModel()

    result = await retrieve_memory(
        make_state(),
        Runtime(context=make_context(model, enabled=False), store=store),
    )

    assert result == {}
    assert model.structured_inputs == []


@pytest.mark.anyio
async def test_respond_injects_only_selected_memory_context() -> None:
    model = MemorySelectingChatModel()
    state = make_state()
    state["memory_context"] = {
        "preferences": {
            "interests": ["nature"],
        },
        "facts": {},
        "history": {},
    }

    await respond(
        state,
        Runtime(context=make_context(model), store=InMemoryStore()),
    )

    model_input = model.seen_messages[-1]
    assert [message.type for message in model_input] == [
        "system",
        "human",
        "human",
    ]
    payload = json.loads(str(model_input[1].content).split("\n", 1)[1])
    assert payload == {
        "preferences": {
            "interests": ["nature"],
        },
        "facts": {},
        "history": {},
    }

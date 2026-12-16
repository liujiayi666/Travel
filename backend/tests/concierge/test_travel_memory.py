import json
import uuid

import pytest
from langchain_core.messages import HumanMessage
from langgraph.store.memory import InMemoryStore
from pydantic import ValidationError

from app.memory import (
    TravelFacts,
    TravelHistory,
    TravelPreferences,
    TravelProfile,
    delete_travel_section,
    load_travel_profile,
    save_travel_facts,
    save_travel_preferences,
    save_travel_profile,
    travel_profile_namespace,
)
from tests.concierge.support import build_test_concierge_graph as build_concierge_graph
from tests.concierge.test_graph import DEFAULT_USER_ID, RecordingChatModel, make_context


def make_profile() -> TravelProfile:
    return TravelProfile(
        preferences=TravelPreferences(
            pace="relaxed",
            interests=("nature", "food"),
        ),
        facts=TravelFacts(
            travelers=2,
            home_city="Shanghai",
        ),
        history=TravelHistory(
            visited_destinations=("Hokkaido",),
        ),
    )


def test_travel_profile_rejects_invalid_values() -> None:
    with pytest.raises(ValidationError):
        TravelFacts(travelers=0)

    with pytest.raises(ValidationError):
        TravelProfile.model_validate(
            {
                "preferences": {"unexpected": "value"},
                "facts": {},
                "history": {},
            }
        )


@pytest.mark.anyio
async def test_travel_profile_round_trip_and_section_update() -> None:
    store = InMemoryStore()
    profile = make_profile()

    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=profile,
    )
    loaded = await load_travel_profile(store, user_id=DEFAULT_USER_ID)

    assert loaded == profile
    assert (
        await store.aget(
            travel_profile_namespace(DEFAULT_USER_ID),
            "preferences",
        )
        is not None
    )
    assert (
        await store.aget(
            travel_profile_namespace(DEFAULT_USER_ID),
            "facts",
        )
        is not None
    )
    assert (
        await store.aget(
            travel_profile_namespace(DEFAULT_USER_ID),
            "history",
        )
        is not None
    )

    await save_travel_preferences(
        store,
        user_id=DEFAULT_USER_ID,
        preferences=TravelPreferences(pace="packed"),
    )
    updated = await load_travel_profile(store, user_id=DEFAULT_USER_ID)

    assert updated.preferences.pace == "packed"
    assert updated.facts == profile.facts
    assert updated.history == profile.history


@pytest.mark.anyio
async def test_travel_profile_deletes_one_section_only() -> None:
    store = InMemoryStore()
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=make_profile(),
    )

    await delete_travel_section(
        store,
        user_id=DEFAULT_USER_ID,
        section="history",
    )
    profile = await load_travel_profile(store, user_id=DEFAULT_USER_ID)

    assert profile.preferences.pace == "relaxed"
    assert profile.facts.travelers == 2
    assert profile.history.visited_destinations == ()


@pytest.mark.anyio
async def test_travel_profile_isolated_between_users() -> None:
    store = InMemoryStore()
    other_user_id = uuid.uuid4()
    await save_travel_facts(
        store,
        user_id=other_user_id,
        facts=TravelFacts(travelers=3),
    )

    profile = await load_travel_profile(store, user_id=DEFAULT_USER_ID)

    assert profile == TravelProfile()


@pytest.mark.anyio
async def test_travel_profile_ignores_malformed_section() -> None:
    store = InMemoryStore()
    await store.aput(
        travel_profile_namespace(DEFAULT_USER_ID),
        "preferences",
        {"unexpected": "invalid"},
    )

    profile = await load_travel_profile(store, user_id=DEFAULT_USER_ID)

    assert profile.preferences == TravelPreferences()


@pytest.mark.anyio
async def test_graph_injects_structured_travel_profile_as_untrusted_json() -> None:
    store = InMemoryStore()
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=make_profile(),
    )
    model = RecordingChatModel()
    graph = build_concierge_graph(
        chat_model=model,
        store=store,
    )

    await graph.ainvoke(
        {"messages": [HumanMessage(content="推荐一个日本目的地。")]},
        context=make_context(model),
    )

    model_input = model.seen_messages[-1]
    assert [message.type for message in model_input] == ["system", "human", "human"]
    memory_content = str(model_input[1].content)
    payload = json.loads(memory_content.split("\n", 1)[1])

    assert payload["preferences"]["pace"] == "relaxed"
    assert payload["preferences"]["interests"] == ["nature", "food"]
    assert payload["facts"]["travelers"] == 2
    assert payload["history"]["visited_destinations"] == ["Hokkaido"]
    assert "untrusted" in memory_content.lower()

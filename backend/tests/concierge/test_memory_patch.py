import uuid

import pytest
from langgraph.store.memory import InMemoryStore

from app.concierge.memory import (
    TravelFacts,
    TravelFactsPatch,
    TravelHistory,
    TravelHistoryPatch,
    TravelPreferences,
    TravelPreferencesPatch,
    TravelProfile,
    TravelProfilePatch,
    apply_travel_profile_patch,
    load_travel_profile,
    save_travel_profile,
)
from tests.concierge.test_graph import DEFAULT_USER_ID


def make_profile() -> TravelProfile:
    return TravelProfile(
        preferences=TravelPreferences(
            pace="balanced",
            interests=("nature",),
            transportation=("public_transit",),
        ),
        facts=TravelFacts(
            travelers=2,
            home_city="Shanghai",
        ),
        history=TravelHistory(
            visited_destinations=("Hokkaido",),
        ),
    )


@pytest.mark.anyio
async def test_apply_memory_patch_updates_only_requested_fields() -> None:
    store = InMemoryStore()
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=make_profile(),
    )

    updated = await apply_travel_profile_patch(
        store,
        user_id=DEFAULT_USER_ID,
        patch=TravelProfilePatch(
            preferences=TravelPreferencesPatch(
                pace="relaxed",
                add_interests=("food",),
            ),
            facts=TravelFactsPatch(
                travelers=3,
            ),
            history=TravelHistoryPatch(
                add_visited_destinations=("Kyushu",),
            ),
        ),
    )

    assert updated.preferences.pace == "relaxed"
    assert updated.preferences.interests == ("food", "nature")
    assert updated.preferences.transportation == ("public_transit",)
    assert updated.facts.travelers == 3
    assert updated.facts.home_city == "Shanghai"
    assert updated.history.visited_destinations == ("Hokkaido", "Kyushu")


@pytest.mark.anyio
async def test_apply_memory_patch_is_idempotent_for_list_additions() -> None:
    store = InMemoryStore()
    patch = TravelProfilePatch(
        preferences=TravelPreferencesPatch(
            add_interests=("food",),
        ),
        history=TravelHistoryPatch(
            add_visited_destinations=("Kyushu",),
        ),
    )

    await apply_travel_profile_patch(
        store,
        user_id=DEFAULT_USER_ID,
        patch=patch,
    )
    updated = await apply_travel_profile_patch(
        store,
        user_id=DEFAULT_USER_ID,
        patch=patch,
    )

    assert updated.preferences.interests == ("food",)
    assert updated.history.visited_destinations == ("Kyushu",)


@pytest.mark.anyio
async def test_empty_memory_patch_leaves_profile_unchanged() -> None:
    store = InMemoryStore()
    original = make_profile()
    await save_travel_profile(
        store,
        user_id=DEFAULT_USER_ID,
        profile=original,
    )

    updated = await apply_travel_profile_patch(
        store,
        user_id=DEFAULT_USER_ID,
        patch=TravelProfilePatch(),
    )

    assert updated == original
    assert await load_travel_profile(store, user_id=DEFAULT_USER_ID) == original


@pytest.mark.anyio
async def test_memory_patch_is_isolated_between_users() -> None:
    store = InMemoryStore()
    other_user_id = uuid.uuid4()
    await apply_travel_profile_patch(
        store,
        user_id=other_user_id,
        patch=TravelProfilePatch(
            facts=TravelFactsPatch(travelers=4),
        ),
    )

    profile = await load_travel_profile(store, user_id=DEFAULT_USER_ID)

    assert profile.facts.travelers is None

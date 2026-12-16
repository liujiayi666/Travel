import uuid
from collections.abc import Mapping

from langgraph.store.base import BaseStore, PutOp
from pydantic import BaseModel, ValidationError

from app.memory.schemas import (
    TravelFacts,
    TravelHistory,
    TravelPreferences,
    TravelProfile,
    TravelProfilePatch,
    TravelProfileSection,
    _normalize_strings,
)

PROFILE_NAMESPACE_VERSION = "v1"


def travel_profile_namespace(user_id: uuid.UUID) -> tuple[str, ...]:
    return (
        "users",
        str(user_id),
        "travel_profile",
        PROFILE_NAMESPACE_VERSION,
    )


def travel_profile_has_content(profile: TravelProfile) -> bool:
    preferences = profile.preferences
    facts = profile.facts
    history = profile.history

    return bool(
        preferences.pace
        or preferences.interests
        or preferences.transportation
        or preferences.accommodation
        or facts.travelers is not None
        or facts.home_city
        or facts.dietary_restrictions
        or history.visited_destinations
    )


def _load_section[ModelT: BaseModel](
    model_type: type[ModelT],
    value: object,
) -> ModelT:
    if not isinstance(value, Mapping):
        return model_type()

    try:
        return model_type.model_validate(dict(value))
    except ValidationError:
        return model_type()


async def load_travel_profile(
    store: BaseStore,
    *,
    user_id: uuid.UUID,
) -> TravelProfile:
    items = await store.asearch(
        travel_profile_namespace(user_id),
        limit=3,
    )
    values = {item.key: item.value for item in items}

    return TravelProfile(
        preferences=_load_section(
            TravelPreferences,
            values.get("preferences"),
        ),
        facts=_load_section(
            TravelFacts,
            values.get("facts"),
        ),
        history=_load_section(
            TravelHistory,
            values.get("history"),
        ),
    )


async def save_travel_profile(
    store: BaseStore,
    *,
    user_id: uuid.UUID,
    profile: TravelProfile,
) -> None:
    namespace = travel_profile_namespace(user_id)
    await store.abatch(
        [
            PutOp(
                namespace,
                "preferences",
                profile.preferences.model_dump(mode="json"),
            ),
            PutOp(
                namespace,
                "facts",
                profile.facts.model_dump(mode="json"),
            ),
            PutOp(
                namespace,
                "history",
                profile.history.model_dump(mode="json"),
            ),
        ]
    )


async def save_travel_preferences(
    store: BaseStore,
    *,
    user_id: uuid.UUID,
    preferences: TravelPreferences,
) -> None:
    await store.aput(
        travel_profile_namespace(user_id),
        "preferences",
        preferences.model_dump(mode="json"),
    )


async def save_travel_facts(
    store: BaseStore,
    *,
    user_id: uuid.UUID,
    facts: TravelFacts,
) -> None:
    await store.aput(
        travel_profile_namespace(user_id),
        "facts",
        facts.model_dump(mode="json"),
    )


async def save_travel_history(
    store: BaseStore,
    *,
    user_id: uuid.UUID,
    history: TravelHistory,
) -> None:
    await store.aput(
        travel_profile_namespace(user_id),
        "history",
        history.model_dump(mode="json"),
    )


async def delete_travel_section(
    store: BaseStore,
    *,
    user_id: uuid.UUID,
    section: TravelProfileSection,
) -> None:
    await store.adelete(
        travel_profile_namespace(user_id),
        section,
    )


def _merge_strings(
    existing: tuple[str, ...],
    additions: tuple[str, ...],
) -> tuple[str, ...]:
    return tuple(
        sorted(
            {
                *existing,
                *_normalize_strings(additions),
            }
        )
    )


async def apply_travel_profile_patch(
    store: BaseStore, *, user_id: uuid.UUID, patch: TravelProfilePatch
) -> TravelProfile:
    if not patch.has_changes():
        return await load_travel_profile(store, user_id=user_id)

    current = await load_travel_profile(store, user_id=user_id)
    preferences = current.preferences
    facts = current.facts
    history = current.history
    preferences_changed = False
    facts_changed = False
    history_changed = False

    if patch.preferences is not None and patch.preferences.has_changes():
        preferences_changed = True
        preferences = TravelPreferences(
            pace=(
                patch.preferences.pace if patch.preferences.pace is not None else preferences.pace
            ),
            interests=_merge_strings(
                preferences.interests,
                patch.preferences.add_interests,
            ),
            transportation=_merge_strings(
                preferences.transportation,
                patch.preferences.add_transportation,
            ),
            accommodation=_merge_strings(
                preferences.accommodation,
                patch.preferences.add_accommodation,
            ),
        )
    if patch.facts is not None and patch.facts.has_changes():
        facts_changed = True
        facts = TravelFacts(
            travelers=(
                patch.facts.travelers if patch.facts.travelers is not None else facts.travelers
            ),
            home_city=patch.facts.home_city or facts.home_city,
            dietary_restrictions=_merge_strings(
                facts.dietary_restrictions,
                patch.facts.add_dietary_restrictions,
            ),
        )
    if patch.history is not None and patch.history.has_changes():
        history_changed = True
        history = TravelHistory(
            visited_destinations=_merge_strings(
                history.visited_destinations,
                patch.history.add_visited_destinations,
            ),
        )

    if preferences_changed:
        await save_travel_preferences(
            store,
            user_id=user_id,
            preferences=preferences,
        )
    if facts_changed:
        await save_travel_facts(
            store,
            user_id=user_id,
            facts=facts,
        )

    if history_changed:
        await save_travel_history(
            store,
            user_id=user_id,
            history=history,
        )

    return TravelProfile(
        preferences=preferences,
        facts=facts,
        history=history,
    )

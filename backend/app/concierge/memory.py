import uuid
from collections.abc import Mapping
from typing import Literal

from langgraph.store.base import BaseStore, PutOp
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

PROFILE_NAMESPACE_VERSION = "v1"

TravelPace = Literal["relaxed", "balanced", "packed"]
TravelProfileSection = Literal["preferences", "facts", "history"]

MemoryFieldId = Literal[
    "preference:pace",
    "preference:interests",
    "preference:transportation",
    "preference:accommodation",
    "fact:travelers",
    "fact:home_city",
    "fact:dietary_restrictions",
    "history:visited_destinations",
]
MemoryValue = str | int | tuple[str, ...]

MemoryContext = dict[
    str,
    dict[str, str | int | list[str]],
]


def _normalize_strings(values: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(dict.fromkeys(value.strip() for value in values if value.strip()))


class TravelPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pace: TravelPace | None = None
    interests: tuple[str, ...] = ()
    transportation: tuple[str, ...] = ()
    accommodation: tuple[str, ...] = ()

    @field_validator(
        "interests",
        "transportation",
        "accommodation",
    )
    @classmethod
    def normalize_lists(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_strings(values)


class TravelFacts(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    travelers: int | None = Field(default=None, ge=1, le=20)
    home_city: str | None = Field(default=None, min_length=1, max_length=100)
    dietary_restrictions: tuple[str, ...] = ()  # 饮食限制

    @field_validator("home_city")
    @classmethod
    def normalize_home_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("dietary_restrictions")
    @classmethod
    def normalize_restrictions(
        cls,
        values: tuple[str, ...],
    ) -> tuple[str, ...]:
        return _normalize_strings(values)


class TravelHistory(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    visited_destinations: tuple[str, ...] = ()

    @field_validator("visited_destinations")
    @classmethod
    def normalize_destinations(
        cls,
        values: tuple[str, ...],
    ) -> tuple[str, ...]:
        return _normalize_strings(values)


class TravelProfile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    version: Literal[1] = 1
    preferences: TravelPreferences = Field(default_factory=TravelPreferences)
    facts: TravelFacts = Field(default_factory=TravelFacts)
    history: TravelHistory = Field(default_factory=TravelHistory)


class TravelPreferencesPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    pace: TravelPace | None = None
    add_interests: tuple[str, ...] = ()
    add_transportation: tuple[str, ...] = ()
    add_accommodation: tuple[str, ...] = ()

    @field_validator(
        "add_interests",
        "add_transportation",
        "add_accommodation",
    )
    @classmethod
    def normalize_lists(cls, values: tuple[str, ...]) -> tuple[str, ...]:
        return _normalize_strings(values)

    def has_changes(self) -> bool:
        return bool(
            self.pace is not None
            or self.add_interests
            or self.add_transportation
            or self.add_accommodation
        )


class TravelFactsPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    travelers: int | None = Field(default=None, ge=1, le=20)
    home_city: str | None = Field(default=None, min_length=1, max_length=100)
    add_dietary_restrictions: tuple[str, ...] = ()

    @field_validator("home_city")
    @classmethod
    def normalize_home_city(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = value.strip()
        return normalized or None

    @field_validator("add_dietary_restrictions")
    @classmethod
    def normalize_restrictions(
        cls,
        values: tuple[str, ...],
    ) -> tuple[str, ...]:
        return _normalize_strings(values)

    def has_changes(self) -> bool:
        return bool(
            self.travelers is not None
            or self.home_city is not None
            or self.add_dietary_restrictions
        )


class TravelHistoryPatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    add_visited_destinations: tuple[str, ...] = ()

    @field_validator("add_visited_destinations")
    @classmethod
    def normalize_destinations(
        cls,
        values: tuple[str, ...],
    ) -> tuple[str, ...]:
        return _normalize_strings(values)

    def has_changes(self) -> bool:
        return bool(self.add_visited_destinations)


class TravelProfilePatch(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    preferences: TravelPreferencesPatch | None = None
    facts: TravelFactsPatch | None = None
    history: TravelHistoryPatch | None = None

    def has_changes(self) -> bool:
        return any(
            section is not None and section.has_changes()
            for section in (
                self.preferences,
                self.facts,
                self.history,
            )
        )


class MemoryCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    id: MemoryFieldId
    section: TravelProfileSection
    field: str
    value: MemoryValue


class MemorySelection(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    selected_ids: tuple[MemoryFieldId, ...] = ()

    @field_validator("selected_ids")
    @classmethod
    def normalize_selected_ids(
        cls,
        values: tuple[MemoryFieldId, ...],
    ) -> tuple[MemoryFieldId, ...]:
        return tuple(dict.fromkeys(values))


def empty_memory_context() -> MemoryContext:
    return {
        "preferences": {},
        "facts": {},
        "history": {},
    }


def memory_context_has_content(context: MemoryContext) -> bool:
    return any(section for section in context.values())


def build_memory_candidates(
    profile: TravelProfile,
) -> tuple[MemoryCandidate, ...]:
    preferences = profile.preferences
    facts = profile.facts
    history = profile.history
    candidates: list[MemoryCandidate] = []

    if preferences.pace is not None:
        candidates.append(
            MemoryCandidate(
                id="preference:pace",
                section="preferences",
                field="pace",
                value=preferences.pace,
            )
        )

    if preferences.interests:
        candidates.append(
            MemoryCandidate(
                id="preference:interests",
                section="preferences",
                field="interests",
                value=preferences.interests,
            )
        )

    if preferences.transportation:
        candidates.append(
            MemoryCandidate(
                id="preference:transportation",
                section="preferences",
                field="transportation",
                value=preferences.transportation,
            )
        )

    if preferences.accommodation:
        candidates.append(
            MemoryCandidate(
                id="preference:accommodation",
                section="preferences",
                field="accommodation",
                value=preferences.accommodation,
            )
        )

    if facts.travelers is not None:
        candidates.append(
            MemoryCandidate(
                id="fact:travelers",
                section="facts",
                field="travelers",
                value=facts.travelers,
            )
        )

    if facts.home_city is not None:
        candidates.append(
            MemoryCandidate(
                id="fact:home_city",
                section="facts",
                field="home_city",
                value=facts.home_city,
            )
        )

    if facts.dietary_restrictions:
        candidates.append(
            MemoryCandidate(
                id="fact:dietary_restrictions",
                section="facts",
                field="dietary_restrictions",
                value=facts.dietary_restrictions,
            )
        )

    if history.visited_destinations:
        candidates.append(
            MemoryCandidate(
                id="history:visited_destinations",
                section="history",
                field="visited_destinations",
                value=history.visited_destinations,
            )
        )

    return tuple(sorted(candidates, key=lambda candidate: candidate.id))


def filter_travel_profile(
    profile: TravelProfile,
    *,
    selected_ids: tuple[MemoryFieldId, ...],
) -> MemoryContext:
    selected = set(selected_ids)
    result = empty_memory_context()

    for candidate in build_memory_candidates(profile):
        if candidate.id not in selected:
            continue

        value: str | int | list[str]
        if isinstance(candidate.value, tuple):
            value = list(candidate.value)
        else:
            value = candidate.value

        result[candidate.section][candidate.field] = value

    return result


def _merge_strings(
    existing: tuple[str, ...],
    additions: tuple[str, ...],
) -> tuple[str, ...]:
    return tuple(
        sorted(
            # set 集合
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
            pace=patch.preferences.pace or preferences.pace,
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

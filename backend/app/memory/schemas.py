from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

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
    dietary_restrictions: tuple[str, ...] = ()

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

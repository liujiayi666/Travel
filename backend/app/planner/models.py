from datetime import date
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

TravelStyle = Literal["relaxed", "balanced", "intensive"]


class DomainModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TravelRequestDraft(DomainModel):
    destination: str | None = Field(default=None, max_length=120)
    destination_ambiguous: bool = False

    days: int | None = None
    travelers: int | None = None
    budget: Decimal | None = None
    currency: str | None = Field(default=None, max_length=8)

    departure_city: str | None = Field(default=None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None

    interests: tuple[str, ...] = Field(default=(), max_length=20)
    must_visit: tuple[str, ...] = Field(default=(), max_length=20)
    travel_style: TravelStyle | None = None
    accommodation_preference: str | None = Field(default=None, max_length=500)
    transportation_preference: str | None = Field(default=None, max_length=500)

    @field_validator(
        "destination",
        "departure_city",
        "accommodation_preference",
        "transportation_preference",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        return normalized or None

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip().upper()
        return normalized or None

    @field_validator("interests", "must_visit", mode="after")
    @classmethod
    def normalize_text_lists(
        cls,
        value: tuple[str, ...],
    ) -> tuple[str, ...]:
        normalized = (item.strip() for item in value)
        return tuple(dict.fromkeys(item for item in normalized if item))


class ValidationIssue(DomainModel):
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)

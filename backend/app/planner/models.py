from datetime import date
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TravelStyle = Literal["relaxed", "balanced", "intensive"]

MIN_TRIP_DAYS = 1
MAX_TRIP_DAYS = 30
MIN_TRAVELERS = 2
MAX_TRAVELERS = 5

PlannerStatus = Literal["needs_clarification", "request_ready"]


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


class RequestAssumption(DomainModel):
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)


class TravelRequest(DomainModel):
    destination: str = Field(min_length=1, max_length=120)

    days: int = Field(ge=MIN_TRIP_DAYS, le=MAX_TRIP_DAYS)
    travelers: int = Field(ge=MIN_TRAVELERS, le=MAX_TRAVELERS)
    budget: Decimal | None = Field(default=None, gt=0)
    currency: str | None = Field(default=None, max_length=8)

    departure_city: str | None = Field(default=None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None

    interests: tuple[str, ...] = Field(default=(), max_length=20)
    must_visit: tuple[str, ...] = Field(default=(), max_length=20)
    travel_style: TravelStyle
    accommodation_preference: str | None = Field(default=None, max_length=500)
    transportation_preference: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_request_invariants(self) -> Self:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("end_date must not be earlier than start_date")

        if self.budget is not None and self.currency is None:
            raise ValueError("currency is required when budget is provided")

        return self


class ValidationIssue(DomainModel):
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)


class RequirementGateResult(DomainModel):
    request: TravelRequest | None
    assumptions: tuple[RequestAssumption, ...]
    warnings: tuple[ValidationIssue, ...]
    issues: tuple[ValidationIssue, ...]
    clarification_question: str | None
    status: PlannerStatus

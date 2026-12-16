from pydantic import Field, model_validator

from app.agents.planner.models import (
    MAX_TRAVELERS,
    MIN_TRAVELERS,
    DayPlanDraft,
    DomainModel,
    TravelRequestDraft,
    TravelStyle,
)


class DurableTravelPreferences(DomainModel):
    travelers: int | None = Field(default=None, ge=MIN_TRAVELERS, le=MAX_TRAVELERS)
    currency: str | None = Field(default=None, pattern=r"^[A-Z]{3}$")
    travel_style: TravelStyle | None = None
    accommodation_preference: str | None = Field(default=None, max_length=500)
    transportation_preference: str | None = Field(default=None, max_length=500)


class PlannerAnalysis(DomainModel):
    is_travel_planning: bool
    request: TravelRequestDraft | None = None
    durable_preferences: DurableTravelPreferences | None = None

    @model_validator(mode="after")
    def require_request_for_travel(self):
        if self.is_travel_planning and self.request is None:
            raise ValueError("Travel planning requests require extracted request fields")
        return self


class ItineraryChunkDraft(DomainModel):
    days: tuple[DayPlanDraft, ...] = Field(min_length=1, max_length=10)


class ConversationSummary(DomainModel):
    summary: str = Field(min_length=1, max_length=4000)

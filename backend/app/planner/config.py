from pydantic import Field

from app.planner.models import (
    MAX_TRAVELERS,
    MAX_TRIP_DAYS,
    MIN_TRAVELERS,
    MIN_TRIP_DAYS,
    DomainModel,
    TravelStyle,
)


class PlannerSettings(DomainModel):
    default_days: int = Field(default=3, ge=MIN_TRIP_DAYS, le=MAX_TRIP_DAYS)
    default_travelers: int = Field(
        default=2,
        ge=MIN_TRAVELERS,
        le=MAX_TRAVELERS,
    )
    default_travel_style: TravelStyle = "balanced"


planner_settings = PlannerSettings()

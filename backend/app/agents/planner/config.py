from pydantic import Field

from app.agents.planner.models import (
    MAX_TRAVELERS,
    MAX_TRIP_DAYS,
    MIN_TRAVELERS,
    MIN_TRIP_DAYS,
    DomainModel,
    TravelStyle,
)


class PlannerSettings(DomainModel):
    default_days: int = Field(default=3, ge=MIN_TRIP_DAYS, le=MAX_TRIP_DAYS)
    default_travelers: int = Field(default=2, ge=MIN_TRAVELERS, le=MAX_TRAVELERS)
    default_travel_style: TravelStyle = "balanced"
    default_currency: str = Field(default="CNY", pattern=r"^[A-Z]{3}$")
    max_plan_repair_attempts: int = Field(
        default=2,
        ge=0,
        le=5,
    )

    def validate_provider_output_limit(self, provider_max_output_tokens: int) -> None:
        if provider_max_output_tokens < 1024:
            raise ValueError(
                "provider max_output_tokens must be at least 1024, "
                f"got {provider_max_output_tokens}"
            )


planner_settings = PlannerSettings()

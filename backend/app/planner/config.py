from pydantic import Field

from app.planner.models import (
    MAX_TRAVELERS,
    MAX_TRIP_DAYS,
    MIN_TRAVELERS,
    MIN_TRIP_DAYS,
    DomainModel,
    TravelStyle,
)

MAX_PLANNING_ATTEMPTS = 3
MAX_PLAN_REPAIRS = 2
MIN_TASK_OUTPUT_TOKENS = 256
MAX_TASK_OUTPUT_TOKENS = 8192


class PlannerSettings(DomainModel):
    default_days: int = Field(default=3, ge=MIN_TRIP_DAYS, le=MAX_TRIP_DAYS)
    default_travelers: int = Field(
        default=2,
        ge=MIN_TRAVELERS,
        le=MAX_TRAVELERS,
    )
    default_travel_style: TravelStyle = "balanced"
    default_currency: str = Field(default="CNY", pattern=r"^[A-Z]{3}$")
    analysis_max_output_tokens: int = Field(
        default=2048,
        ge=MIN_TASK_OUTPUT_TOKENS,
        le=MAX_TASK_OUTPUT_TOKENS,
    )
    day_plan_max_output_tokens: int = Field(
        default=4096,
        ge=MIN_TASK_OUTPUT_TOKENS,
        le=MAX_TASK_OUTPUT_TOKENS,
    )
    max_planning_attempts: int = Field(
        default=MAX_PLANNING_ATTEMPTS,
        ge=1,
        le=MAX_PLANNING_ATTEMPTS,
    )
    max_plan_repairs: int = Field(
        default=MAX_PLAN_REPAIRS,
        ge=0,
        le=MAX_PLAN_REPAIRS,
    )

    def validate_provider_output_limit(self, provider_max_output_tokens: int) -> None:
        if provider_max_output_tokens < MIN_TASK_OUTPUT_TOKENS:
            raise ValueError(
                "provider max_output_tokens must be at least "
                f"{MIN_TASK_OUTPUT_TOKENS}, got {provider_max_output_tokens}"
            )

        requested_budgets = {
            "analysis_max_output_tokens": self.analysis_max_output_tokens,
            "day_plan_max_output_tokens": self.day_plan_max_output_tokens,
        }
        invalid_budgets = {
            field: budget
            for field, budget in requested_budgets.items()
            if budget > provider_max_output_tokens
        }
        if invalid_budgets:
            details = ", ".join(f"{field}={budget}" for field, budget in invalid_budgets.items())
            raise ValueError(
                f"{details} exceed provider max_output_tokens={provider_max_output_tokens}"
            )


planner_settings = PlannerSettings()

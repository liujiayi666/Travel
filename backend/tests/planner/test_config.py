import pytest
from pydantic import ValidationError

from app.agents.planner.config import PlannerSettings
from app.agents.planner.models import MAX_TRAVELERS, MAX_TRIP_DAYS
from app.core.config import Settings


def test_planner_settings_provide_local_defaults() -> None:
    settings = PlannerSettings()

    assert settings.default_days == 3
    assert settings.default_travelers == 2
    assert settings.default_travel_style == "balanced"
    assert settings.default_currency == "CNY"
    assert settings.max_plan_repair_attempts == 2


def test_planner_settings_accept_explicit_local_overrides() -> None:
    settings = PlannerSettings(
        default_days=6,
        default_travelers=3,
        default_travel_style="relaxed",
    )

    assert settings.default_days == 6
    assert settings.default_travelers == 3
    assert settings.default_travel_style == "relaxed"


def test_planner_settings_require_minimum_provider_output_budget() -> None:
    settings = PlannerSettings()

    settings.validate_provider_output_limit(1024)
    with pytest.raises(ValueError, match="at least 1024"):
        settings.validate_provider_output_limit(1023)


def test_default_provider_output_limits_cover_planner_tasks() -> None:
    planner = PlannerSettings()

    for field in ("deepseek_max_token", "glm_max_token"):
        provider_limit = Settings.model_fields[field].default
        assert isinstance(provider_limit, int)
        planner.validate_provider_output_limit(provider_limit)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("default_days", 0),
        ("default_days", MAX_TRIP_DAYS + 1),
        ("default_travelers", 1),
        ("default_travelers", MAX_TRAVELERS + 1),
        ("default_travel_style", "fast"),
        ("default_currency", "cny"),
        ("max_plan_repair_attempts", -1),
        ("max_plan_repair_attempts", 6),
    ],
)
def test_planner_settings_reject_invalid_local_values(
    field: str,
    value: object,
) -> None:
    with pytest.raises(ValidationError):
        PlannerSettings.model_validate({field: value})

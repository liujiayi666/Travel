import pytest
from pydantic import ValidationError

from app.planner.config import PlannerSettings
from app.planner.models import MAX_TRAVELERS, MAX_TRIP_DAYS


def test_planner_settings_provide_local_defaults() -> None:
    settings = PlannerSettings()

    assert settings.default_days == 3
    assert settings.default_travelers == 2
    assert settings.default_travel_style == "balanced"


def test_planner_settings_accept_explicit_local_overrides() -> None:
    settings = PlannerSettings(
        default_days=6,
        default_travelers=3,
        default_travel_style="relaxed",
    )

    assert settings.default_days == 6
    assert settings.default_travelers == 3
    assert settings.default_travel_style == "relaxed"


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("default_days", 0),
        ("default_days", MAX_TRIP_DAYS + 1),
        ("default_travelers", 1),
        ("default_travelers", MAX_TRAVELERS + 1),
        ("default_travel_style", "fast"),
    ],
)
def test_planner_settings_reject_invalid_local_values(
    field: str,
    value: object,
) -> None:
    with pytest.raises(ValidationError):
        PlannerSettings.model_validate({field: value})

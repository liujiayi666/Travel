import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.planner.config import PlannerSettings
from app.planner.models import MAX_TRAVELERS, MAX_TRIP_DAYS
from app.planner.node_profiles import planner_node_profile


def test_planner_settings_provide_local_defaults() -> None:
    settings = PlannerSettings()

    assert settings.default_days == 3
    assert settings.default_travelers == 2
    assert settings.default_travel_style == "balanced"
    assert settings.default_currency == "CNY"
    assert settings.analysis_max_output_tokens == 2048
    assert settings.day_plan_max_output_tokens == 4096
    assert settings.max_planning_attempts == 3
    assert settings.max_plan_repairs == 2
    assert settings.output_token_limit("analyze_requirements") == 2048
    assert settings.output_token_limit("plan_day") == 4096


def test_planner_settings_accept_explicit_local_overrides() -> None:
    settings = PlannerSettings(
        default_days=6,
        default_travelers=3,
        default_travel_style="relaxed",
    )

    assert settings.default_days == 6
    assert settings.default_travelers == 3
    assert settings.default_travel_style == "relaxed"


def test_planner_settings_require_provider_output_budget_to_cover_tasks() -> None:
    settings = PlannerSettings()

    with pytest.raises(
        ValueError,
        match="analyze_requirements=2048",
    ):
        settings.validate_provider_output_limit(1000)


def test_node_profiles_centrally_own_prompts_and_token_limits() -> None:
    settings = PlannerSettings(
        analysis_max_output_tokens=1024,
        day_plan_max_output_tokens=3072,
    )

    analysis = planner_node_profile("analyze_requirements", settings)
    day_plan = planner_node_profile("plan_day", settings)

    assert analysis.max_output_tokens == 1024
    assert day_plan.max_output_tokens == 3072
    assert "submit_" not in analysis.system_prompt
    assert "submit_" not in day_plan.system_prompt


def test_default_provider_output_limits_cover_planner_tasks() -> None:
    planner = PlannerSettings()

    for field in ("deepseek_max_token", "glm_max_token", "gemini_max_token"):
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
        ("analysis_max_output_tokens", 0),
        ("day_plan_max_output_tokens", 0),
        ("max_planning_attempts", 4),
        ("max_plan_repairs", 3),
    ],
)
def test_planner_settings_reject_invalid_local_values(
    field: str,
    value: object,
) -> None:
    with pytest.raises(ValidationError):
        PlannerSettings.model_validate({field: value})

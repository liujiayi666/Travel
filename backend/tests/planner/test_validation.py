from datetime import date
from decimal import Decimal

import pytest

from app.planner.config import PlannerSettings
from app.planner.models import TravelRequest, TravelRequestDraft
from app.planner.validation import evaluate_travel_request


def test_valid_request_is_built_from_explicit_values() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(
            destination="里斯本",
            days=5,
            travelers=2,
            budget=Decimal(12000),
            currency="CNY",
            interests=("历史建筑",),
            must_visit=("贝伦塔",),
            travel_style="balanced",
        ),
        PlannerSettings(),
    )

    assert result.status == "request_ready"
    assert result.request == TravelRequest(
        destination="里斯本",
        days=5,
        travelers=2,
        budget=Decimal(12000),
        currency="CNY",
        interests=("历史建筑",),
        must_visit=("贝伦塔",),
        travel_style="balanced",
    )
    assert result.assumptions == ()
    assert result.issues == ()
    assert result.warnings == ()
    assert result.clarification_question is None
    assert result.request is not None
    assert not hasattr(result.request, "destination_ambiguous")


def test_missing_optional_values_are_recorded_as_assumptions() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(destination="大阪"),
        PlannerSettings(
            default_days=6,
            default_travelers=3,
            default_travel_style="relaxed",
        ),
    )

    assert result.status == "request_ready"
    assert result.request == TravelRequest(
        destination="大阪",
        days=6,
        travelers=3,
        travel_style="relaxed",
    )
    assert {assumption.code for assumption in result.assumptions} == {
        "days_defaulted",
        "travelers_defaulted",
        "travel_style_defaulted",
    }


@pytest.mark.parametrize(
    ("draft", "expected_code"),
    [
        (
            TravelRequestDraft(destination="上海", days=0),
            "days_invalid",
        ),
        (
            TravelRequestDraft(destination="上海", travelers=1),
            "travelers_invalid",
        ),
        (
            TravelRequestDraft(
                destination="上海",
                budget=Decimal(-1),
                currency="CNY",
            ),
            "budget_invalid",
        ),
        (
            TravelRequestDraft(destination="上海", budget=Decimal(1000)),
            "budget_currency_missing",
        ),
        (
            TravelRequestDraft(
                destination="上海",
                start_date=date(2026, 12, 10),
                end_date=date(2026, 12, 1),
            ),
            "date_range_invalid",
        ),
    ],
)
def test_semantically_invalid_values_block_the_request(
    draft: TravelRequestDraft,
    expected_code: str,
) -> None:
    result = evaluate_travel_request(draft, PlannerSettings())

    assert result.status == "needs_clarification"
    assert result.request is None
    assert expected_code in {issue.code for issue in result.issues}


def test_missing_destination_returns_clarification_not_exception() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(),
        PlannerSettings(),
    )

    assert result.status == "needs_clarification"
    assert result.request is None
    assert {issue.code for issue in result.issues} == {"destination_missing"}
    assert result.clarification_question == "请告诉我这次旅行想去哪里？"


def test_ambiguous_destination_returns_clarification() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(
            destination="上海",
            destination_ambiguous=True,
        ),
        PlannerSettings(),
    )

    assert result.status == "needs_clarification"
    assert result.request is None
    assert {issue.code for issue in result.issues} == {"destination_ambiguous"}
    assert result.clarification_question == "请明确这次旅行最主要的目的地。"

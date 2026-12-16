from datetime import date
from decimal import Decimal

import pytest

from app.agents.planner.config import PlannerSettings
from app.agents.planner.models import (
    CostItem,
    DayPlanDraft,
    ItineraryActivity,
    ItineraryDay,
    TravelPlan,
    TravelRequest,
    TravelRequestDraft,
)
from app.agents.planner.validation import (
    evaluate_travel_request,
    validate_day_plan,
    validate_travel_plan,
)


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
        currency="CNY",
        travel_style="relaxed",
    )
    assert {assumption.code for assumption in result.assumptions} == {
        "days_defaulted",
        "travelers_defaulted",
        "travel_style_defaulted",
        "currency_defaulted",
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
            TravelRequestDraft(
                destination="上海",
                budget=Decimal(1000),
                currency="credits",
            ),
            "currency_invalid",
        ),
        (
            TravelRequestDraft(
                destination="上海",
                start_date=date(2026, 12, 10),
                end_date=date(2026, 12, 1),
            ),
            "date_range_invalid",
        ),
        (
            TravelRequestDraft(
                destination="上海",
                days=2,
                start_date=date(2026, 12, 10),
                end_date=date(2026, 12, 14),
            ),
            "date_days_mismatch",
        ),
        (
            TravelRequestDraft(
                destination="上海",
                end_date=date(2026, 12, 14),
            ),
            "date_range_incomplete",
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


def test_explicit_date_range_derives_days_without_default_day_assumption() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(
            destination="上海",
            start_date=date(2026, 12, 10),
            end_date=date(2026, 12, 14),
        ),
        PlannerSettings(),
    )

    assert result.status == "request_ready"
    assert result.request is not None
    assert result.request.days == 5
    assert result.request.start_date == date(2026, 12, 10)
    assert result.request.end_date == date(2026, 12, 14)
    assert [assumption.code for assumption in result.assumptions] == [
        "days_from_date_range",
        "travelers_defaulted",
        "travel_style_defaulted",
        "currency_defaulted",
    ]


def test_invalid_currency_returns_clear_clarification() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(
            destination="巴黎",
            budget=Decimal(1000),
            currency="credits",
        ),
        PlannerSettings(),
    )

    assert result.status == "needs_clarification"
    assert {issue.code for issue in result.issues} == {"currency_invalid"}
    assert result.clarification_question == "请使用三字母币种代码，例如 CNY、USD 或 EUR。"


def test_missing_budget_currency_uses_default_currency() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(
            destination="巴黎",
            budget=Decimal(1000),
        ),
        PlannerSettings(),
    )

    assert result.status == "request_ready"
    assert result.request is not None
    assert result.request.currency == "CNY"
    assert "currency_defaulted" in {assumption.code for assumption in result.assumptions}


def test_per_person_budget_is_normalized_to_whole_party_total() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(
            destination="云南",
            days=3,
            travelers=2,
            budget=Decimal(1000),
            budget_scope="per_person",
            currency="CNY",
        ),
        PlannerSettings(),
    )

    assert result.status == "request_ready"
    assert result.request is not None
    assert result.request.budget == Decimal(2000)
    assert "budget_per_person_converted" in {assumption.code for assumption in result.assumptions}


def test_explicit_budget_inclusions_are_propagated_to_the_request() -> None:
    result = evaluate_travel_request(
        TravelRequestDraft(
            destination="云南",
            days=3,
            travelers=2,
            budget=Decimal(1000),
            budget_scope="total",
            budget_includes=("round_trip_transport", "accommodation"),
            currency="CNY",
        ),
        PlannerSettings(),
    )

    assert result.status == "request_ready"
    assert result.request is not None
    assert result.request.budget == Decimal(1000)
    assert result.request.budget_includes == (
        "round_trip_transport",
        "accommodation",
    )


@pytest.mark.parametrize(
    ("currency", "expected"),
    [
        ("人民币", "CNY"),
        ("美元", "USD"),
        ("euros", "EUR"),
        ("GBP", "GBP"),
    ],
)
def test_currency_aliases_normalize_to_iso_codes(
    currency: str,
    expected: str,
) -> None:
    draft = TravelRequestDraft(
        destination="巴黎",
        budget=Decimal(1000),
        currency=currency,
    )

    assert draft.currency == expected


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


def test_day_plan_validates_activity_density() -> None:
    day_plan = DayPlanDraft(
        title="空的一天",
        activities=(),
        cost_items=(),
    )

    issues = validate_day_plan(2, day_plan)

    assert tuple(issue.code for issue in issues) == ("activity_density_invalid",)
    assert "第 2 天" in issues[0].message


def test_global_plan_validates_must_visit_budget_and_missing_costs() -> None:
    request = TravelRequest(
        destination="里斯本",
        days=1,
        travelers=2,
        budget=Decimal(500),
        currency="CNY",
        must_visit=("贝伦塔",),
        travel_style="balanced",
    )
    plan = TravelPlan(
        title="里斯本一日计划",
        summary="老城步行",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                title="老城",
                activities=(
                    ItineraryActivity(
                        title="老城步行",
                        description="在老城步行。",
                        location="阿尔法玛",
                        time_of_day="morning",
                    ),
                ),
            ),
        ),
        cost_items=(),
        estimated_total=Decimal(0),
    )

    issues = validate_travel_plan(request, plan)

    assert {issue.code for issue in issues} == {
        "must_visit_missing",
        "plan_costs_missing",
    }


def test_global_plan_accepts_cost_equal_to_budget_and_normalized_title_match() -> None:
    request = TravelRequest(
        destination="里斯本",
        days=1,
        travelers=2,
        budget=Decimal(500),
        currency="CNY",
        must_visit=("贝伦塔",),
        travel_style="balanced",
    )
    plan = TravelPlan(
        title="里斯本一日计划",
        summary="贝伦区",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                title="贝伦区",
                activities=(
                    ItineraryActivity(
                        title=" 贝伦塔 ",
                        description="参观贝伦塔。",
                        location="Torre de Belém",
                        time_of_day="morning",
                    ),
                ),
            ),
        ),
        cost_items=(
            CostItem(
                category="activities",
                label="活动估算",
                amount=Decimal(500),
                basis="一般估算。",
            ),
        ),
        estimated_total=Decimal(500),
    )

    assert validate_travel_plan(request, plan) == ()


def test_global_plan_requires_positive_costs_for_requested_budget_inclusions() -> None:
    request = TravelRequest(
        destination="云南",
        departure_city="北京",
        days=3,
        travelers=2,
        budget=Decimal(1000),
        currency="CNY",
        budget_includes=("round_trip_transport", "accommodation"),
        travel_style="balanced",
    )
    plan = TravelPlan(
        title="云南三日计划",
        summary="昆明市区游览",
        currency="CNY",
        days=(
            ItineraryDay(
                day_number=1,
                title="昆明",
                activities=(
                    ItineraryActivity(
                        title="翠湖公园",
                        description="市区步行。",
                        location="翠湖",
                        time_of_day="morning",
                    ),
                ),
            ),
        ),
        cost_items=(
            CostItem(
                category="activities",
                label="市内活动",
                amount=Decimal(100),
                basis="粗略估算。",
            ),
        ),
        estimated_total=Decimal(100),
    )

    issues = validate_travel_plan(request, plan)

    missing_inclusion_issues = [
        issue for issue in issues if issue.code == "budget_inclusion_missing"
    ]
    assert len(missing_inclusion_issues) == 2
    assert any("往返大交通" in issue.message for issue in missing_inclusion_issues)
    assert any("住宿" in issue.message for issue in missing_inclusion_issues)

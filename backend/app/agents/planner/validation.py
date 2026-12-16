import unicodedata
from decimal import Decimal

from pydantic import ValidationError

from app.agents.planner.config import PlannerSettings
from app.agents.planner.models import (
    MAX_ACTIVITIES_PER_DAY,
    MAX_TRAVELERS,
    MAX_TRIP_DAYS,
    MIN_ACTIVITIES_PER_DAY,
    MIN_TRAVELERS,
    MIN_TRIP_DAYS,
    BudgetInclusion,
    CostCategory,
    DayPlanDraft,
    RequestAssumption,
    RequirementGateResult,
    TravelPlan,
    TravelRequest,
    TravelRequestDraft,
    TravelStyle,
    ValidationIssue,
)

_CLARIFICATION_BY_ISSUE = {
    "destination_missing": "请告诉我这次旅行想去哪里？",
    "destination_ambiguous": "请明确这次旅行最主要的目的地。",
    "days_invalid": (f"出行天数需要是 {MIN_TRIP_DAYS} 到 {MAX_TRIP_DAYS} 天，请告诉我具体天数。"),
    "travelers_invalid": (f"同行人数需要是 {MIN_TRAVELERS} 到 {MAX_TRAVELERS} 人，请确认人数。"),
    "budget_invalid": "预算需要是大于 0 的金额，请确认预算。",
    "currency_invalid": "请使用三字母币种代码，例如 CNY、USD 或 EUR。",
    "date_range_invalid": "结束日期不能早于开始日期，请确认旅行日期。",
    "date_range_incomplete": "请同时提供开始和结束日期，或只提供开始日期与旅行天数。",
    "date_days_mismatch": "出行天数与起止日期不一致，请确认保留哪一组信息。",
}

_BUDGET_INCLUSION_CATEGORIES: dict[BudgetInclusion, CostCategory] = {
    "round_trip_transport": "round_trip_transport",
    "accommodation": "accommodation",
    "meals": "meals",
    "local_transport": "transport",
    "activities": "activities",
}

_BUDGET_INCLUSION_LABELS: dict[BudgetInclusion, str] = {
    "round_trip_transport": "往返大交通",
    "accommodation": "住宿",
    "meals": "餐饮",
    "local_transport": "当地交通",
    "activities": "活动",
}


def evaluate_travel_request(
    draft: TravelRequestDraft,
    planner_settings: PlannerSettings,
) -> RequirementGateResult:
    issues: list[ValidationIssue] = []
    assumptions: list[RequestAssumption] = []

    destination = draft.destination
    if destination is None:
        issues.append(
            ValidationIssue(
                code="destination_missing",
                message="用户没有提供明确的旅行目的地。",
            )
        )
    # TODO: 未来可以支持多目的地旅行
    elif draft.destination_ambiguous:
        issues.append(
            ValidationIssue(
                code="destination_ambiguous",
                message="用户同时提及多个目的地，主要目的地不明确。",
            )
        )

    days = draft.days
    if (
        draft.start_date is not None
        and draft.end_date is not None
        and draft.end_date >= draft.start_date
    ):
        date_range_days = (draft.end_date - draft.start_date).days + 1
        if days is None:
            days = date_range_days
            assumptions.append(
                RequestAssumption(
                    code="days_from_date_range",
                    message=f"根据起止日期推导出行天数为 {days} 天。",
                )
            )
        elif days != date_range_days:
            issues.append(
                ValidationIssue(
                    code="date_days_mismatch",
                    message=(f"起止日期包含 {date_range_days} 天，但出行天数为 {days} 天。"),
                )
            )
    elif days is None:
        if draft.start_date is not None and draft.end_date is not None:
            pass
        elif draft.end_date is not None and draft.start_date is None:
            issues.append(
                ValidationIssue(
                    code="date_range_incomplete",
                    message="只有结束日期，缺少开始日期。",
                )
            )
        else:
            days = planner_settings.default_days
            assumptions.append(
                RequestAssumption(
                    code="days_defaulted",
                    message=f"未提供出行天数，使用应用默认值 {days} 天。",
                )
            )

    if days is not None and not MIN_TRIP_DAYS <= days <= MAX_TRIP_DAYS:
        issues.append(
            ValidationIssue(
                code="days_invalid",
                message=(f"出行天数必须在 {MIN_TRIP_DAYS} 到 {MAX_TRIP_DAYS} 天之间。"),
            )
        )

    travelers = draft.travelers
    if travelers is None:
        travelers = planner_settings.default_travelers
        assumptions.append(
            RequestAssumption(
                code="travelers_defaulted",
                message=f"未提供同行人数，使用应用默认值 {travelers} 人。",
            )
        )
    elif not MIN_TRAVELERS <= travelers <= MAX_TRAVELERS:
        issues.append(
            ValidationIssue(
                code="travelers_invalid",
                message=(f"同行人数必须在 {MIN_TRAVELERS} 到 {MAX_TRAVELERS} 人之间。"),
            )
        )

    travel_style = draft.travel_style
    if travel_style is None:
        travel_style = planner_settings.default_travel_style
        assumptions.append(
            RequestAssumption(
                code="travel_style_defaulted",
                message=(f"未提供旅行风格，使用应用默认值 {travel_style}。"),
            )
        )

    budget = draft.budget
    if budget is not None and draft.budget_scope == "per_person":
        budget *= travelers
        assumptions.append(
            RequestAssumption(
                code="budget_per_person_converted",
                message=(f"按 {travelers} 人将人均预算换算为 {budget:.2f} 元的整趟行程总预算。"),
            )
        )

    if budget is not None and budget <= 0:
        issues.append(
            ValidationIssue(
                code="budget_invalid",
                message="预算必须大于 0。",
            )
        )

    currency = draft.currency
    if currency is None:
        currency = planner_settings.default_currency
        assumptions.append(
            RequestAssumption(
                code="currency_defaulted",
                message=f"未明确币种，使用应用默认值 {currency}。",
            )
        )
    elif not _is_supported_currency(currency):
        issues.append(
            ValidationIssue(
                code="currency_invalid",
                message="币种必须是三个 ASCII 大写字母。",
            )
        )

    if (
        draft.start_date is not None
        and draft.end_date is not None
        and draft.end_date < draft.start_date
    ):
        issues.append(
            ValidationIssue(
                code="date_range_invalid",
                message="结束日期不能早于开始日期。",
            )
        )

    warnings: tuple[ValidationIssue, ...] = ()

    if issues:
        blocking_issues = tuple(issues)
        return RequirementGateResult(
            request=None,
            assumptions=tuple(assumptions),
            warnings=warnings,
            issues=blocking_issues,
            clarification_question=_clarification_question(blocking_issues),
            status="needs_clarification",
        )
    # 理论上不可达
    if destination is None:
        raise RuntimeError("Requirement gate reached ready state without a destination")
    if days is None:
        raise RuntimeError("Requirement gate reached ready state without trip duration")

    try:
        request = _build_travel_request(
            draft,
            destination=destination,
            days=days,
            travelers=travelers,
            budget=budget,
            currency=currency,
            travel_style=travel_style,
        )
    except ValidationError as exc:
        # 走到这里说明门禁规则与最终领域模型发生了代码级漂移。
        raise RuntimeError("Requirement gate produced an invalid TravelRequest") from exc

    return RequirementGateResult(
        request=request,
        assumptions=tuple(assumptions),
        warnings=warnings,
        issues=(),
        clarification_question=None,
        status="request_ready",
    )


def _clarification_question(
    issues: tuple[ValidationIssue, ...],
) -> str:
    questions = tuple(
        dict.fromkeys(
            _CLARIFICATION_BY_ISSUE[issue.code]
            for issue in issues
            if issue.code in _CLARIFICATION_BY_ISSUE
        )
    )
    if not questions:
        return "请补充或更正旅行需求后再继续。"
    return "\n".join(questions)


def _build_travel_request(
    draft: TravelRequestDraft,
    *,
    destination: str,
    days: int,
    travelers: int,
    budget: Decimal | None,
    currency: str,
    travel_style: TravelStyle,
) -> TravelRequest:
    return TravelRequest(
        destination=destination,
        days=days,
        travelers=travelers,
        budget=budget,
        currency=currency,
        budget_includes=draft.budget_includes,
        departure_city=draft.departure_city,
        start_date=draft.start_date,
        end_date=draft.end_date,
        interests=draft.interests,
        must_visit=draft.must_visit,
        travel_style=travel_style,
        accommodation_preference=draft.accommodation_preference,
        transportation_preference=draft.transportation_preference,
    )


def validate_day_plan(
    day_number: int,
    draft: DayPlanDraft,
) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []

    activity_count = len(draft.activities)
    if not MIN_ACTIVITIES_PER_DAY <= activity_count <= MAX_ACTIVITIES_PER_DAY:
        issues.append(
            ValidationIssue(
                code="activity_density_invalid",
                message=(
                    f"第 {day_number} 天必须安排 "
                    f"{MIN_ACTIVITIES_PER_DAY} 到 "
                    f"{MAX_ACTIVITIES_PER_DAY} 个活动，"
                    f"实际为 {activity_count} 个。"
                ),
            )
        )

    return tuple(issues)


def validate_travel_plan(
    request: TravelRequest,
    plan: TravelPlan,
) -> tuple[ValidationIssue, ...]:
    issues: list[ValidationIssue] = []

    if len(plan.days) != request.days:
        issues.append(
            ValidationIssue(
                code="plan_days_mismatch",
                message=(f"计划必须包含 {request.days} 天，实际包含 {len(plan.days)} 天。"),
            )
        )

    for day in plan.days:
        activity_count = len(day.activities)
        if not MIN_ACTIVITIES_PER_DAY <= activity_count <= MAX_ACTIVITIES_PER_DAY:
            issues.append(
                ValidationIssue(
                    code="activity_density_invalid",
                    message=(
                        f"第 {day.day_number} 天必须安排 "
                        f"{MIN_ACTIVITIES_PER_DAY} 到 "
                        f"{MAX_ACTIVITIES_PER_DAY} 个活动，"
                        f"实际为 {activity_count} 个。"
                    ),
                )
            )

    searchable_places = tuple(
        normalize_place_name(value)
        for day in plan.days
        for activity in day.activities
        for value in (activity.title, activity.location)
        if value is not None
    )

    for must_visit in request.must_visit:
        normalized_must_visit = normalize_place_name(must_visit)
        if not any(normalized_must_visit in place for place in searchable_places):
            issues.append(
                ValidationIssue(
                    code="must_visit_missing",
                    message=(f"必去景点「{must_visit}」未出现在任何活动的 title 或 location 中。"),
                )
            )

    currency_matches = request.currency is None or plan.currency == request.currency
    if not currency_matches:
        issues.append(
            ValidationIssue(
                code="plan_currency_mismatch",
                message=(f"计划币种必须是 {request.currency}，实际为 {plan.currency}。"),
            )
        )

    if not plan.cost_items:
        issues.append(
            ValidationIssue(
                code="plan_costs_missing",
                message="计划没有任何费用分项，无法验证预算。",
            )
        )

    positive_cost_categories = {item.category for item in plan.cost_items if item.amount > 0}
    for inclusion in request.budget_includes:
        required_category = _BUDGET_INCLUSION_CATEGORIES[inclusion]
        if required_category not in positive_cost_categories:
            label = _BUDGET_INCLUSION_LABELS[inclusion]
            issues.append(
                ValidationIssue(
                    code="budget_inclusion_missing",
                    message=(f"用户要求预算包含{label}，但计划费用分项中没有对应的正数费用估算。"),
                )
            )

    if request.budget is not None and currency_matches and plan.estimated_total > request.budget:
        issues.append(
            ValidationIssue(
                code="budget_exceeded",
                message=(
                    f"计划费用合计 {plan.estimated_total:.2f} {plan.currency}，"
                    f"超过预算 {request.budget:.2f} {request.currency}。"
                ),
            )
        )

    return tuple(issues)


def normalize_place_name(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).casefold()
    return " ".join(normalized.split())


def _is_supported_currency(value: str) -> bool:
    return len(value) == 3 and value.isascii() and value.isalpha() and value.isupper()

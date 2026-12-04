from pydantic import ValidationError

from app.planner.config import PlannerSettings
from app.planner.models import (
    MAX_TRAVELERS,
    MAX_TRIP_DAYS,
    MIN_TRAVELERS,
    MIN_TRIP_DAYS,
    RequestAssumption,
    RequirementGateResult,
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
    "budget_currency_missing": "请告诉我预算使用的币种。",
    "date_range_invalid": "结束日期不能早于开始日期，请确认旅行日期。",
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
    if days is None:
        days = planner_settings.default_days
        assumptions.append(
            RequestAssumption(
                code="days_defaulted",
                message=f"未提供出行天数，使用应用默认值 {days} 天。",
            )
        )
    elif not MIN_TRIP_DAYS <= days <= MAX_TRIP_DAYS:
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

    if draft.budget is not None and draft.budget <= 0:
        issues.append(
            ValidationIssue(
                code="budget_invalid",
                message="预算必须大于 0。",
            )
        )

    if draft.budget is not None and draft.currency is None:
        issues.append(
            ValidationIssue(
                code="budget_currency_missing",
                message="提供预算时必须明确币种。",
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

    try:
        request = _build_travel_request(
            draft,
            destination=destination,
            days=days,
            travelers=travelers,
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
    travel_style: TravelStyle,
) -> TravelRequest:
    return TravelRequest(
        destination=destination,
        days=days,
        travelers=travelers,
        budget=draft.budget,
        currency=draft.currency,
        departure_city=draft.departure_city,
        start_date=draft.start_date,
        end_date=draft.end_date,
        interests=draft.interests,
        must_visit=draft.must_visit,
        travel_style=travel_style,
        accommodation_preference=draft.accommodation_preference,
        transportation_preference=draft.transportation_preference,
    )

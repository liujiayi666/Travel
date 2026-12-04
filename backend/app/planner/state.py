from typing import NotRequired, TypedDict

from app.planner.models import (
    DayPlanDraft,
    RequirementGateResult,
    TravelPlan,
    TravelRequestDraft,
    ValidationIssue,
)


class TravelState(TypedDict):
    user_message: str
    request_draft: NotRequired[TravelRequestDraft]
    requirements: NotRequired[RequirementGateResult]
    current_day_number: NotRequired[int]
    current_day_plan: NotRequired[DayPlanDraft | None]
    day_plans: NotRequired[tuple[DayPlanDraft, ...]]
    day_planning_attempts: NotRequired[tuple[int, ...]]
    current_day_issues: NotRequired[tuple[ValidationIssue, ...]]
    repair_mode: NotRequired[bool]
    plan_repair_attempts: NotRequired[int]
    plan: NotRequired[TravelPlan]
    plan_issues: NotRequired[tuple[ValidationIssue, ...]]
    total_planning_attempts: NotRequired[int]
    final_message: NotRequired[str]

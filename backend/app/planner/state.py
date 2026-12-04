from typing import NotRequired, TypedDict

from app.planner.models import (
    RequirementGateResult,
    TravelPlanDraft,
    TravelRequestDraft,
)


class TravelState(TypedDict):
    user_message: str
    request_draft: NotRequired[TravelRequestDraft]
    requirements: NotRequired[RequirementGateResult]
    generated_plan: NotRequired[TravelPlanDraft]

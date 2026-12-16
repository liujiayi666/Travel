from decimal import Decimal
from typing import NotRequired, TypedDict

from langchain_core.messages import BaseMessage

from app.agents.planner.models import (
    RequirementGateResult,
    TravelPlan,
    TravelRequestDraft,
    ValidationIssue,
)
from app.agents.planner.schemas import DurableTravelPreferences


class TravelState(TypedDict):
    user_message: str
    history: NotRequired[tuple[BaseMessage, ...]]
    history_last_message_id: NotRequired[str]
    conversation_summary: NotRequired[str]
    summary_through_message_id: NotRequired[str]
    is_travel_planning: NotRequired[bool]
    request_draft: NotRequired[TravelRequestDraft | None]
    durable_preferences: NotRequired[DurableTravelPreferences | None]
    requirements: NotRequired[RequirementGateResult | None]
    plan: NotRequired[TravelPlan | None]
    plan_issues: NotRequired[tuple[ValidationIssue, ...] | None]
    final_message: NotRequired[str | None]
    plan_repair_attempts: NotRequired[int]
    budget_override: NotRequired[Decimal | None]
    prioritize_low_cost: NotRequired[bool]

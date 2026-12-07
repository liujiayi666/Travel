import uuid
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.conversations.schemas import AssistantMessageResponse
from app.llm.contracts import LlmUsage
from app.planner.models import (
    RequestAssumption,
    TravelPlan,
    ValidationIssue,
)


class PlannerSendMessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: uuid.UUID
    status: Literal[
        "completed",
        "completed_with_warnings",
        "needs_clarification",
    ]
    message: AssistantMessageResponse
    plan: TravelPlan | None
    assumptions: list[RequestAssumption]
    warnings: list[ValidationIssue]
    usage: LlmUsage

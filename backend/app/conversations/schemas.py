import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.agents.planner.models import RequestAssumption, TravelPlan, ValidationIssue
from app.agents.planner.preview import ItineraryPreviewArtifact
from app.llm_langchain.usage import LlmUsage

MAX_TEXT_CHARS_PER_MESSAGE = 4000


class ConversationCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    message: str = Field(min_length=1, max_length=MAX_TEXT_CHARS_PER_MESSAGE)

    @field_validator("message", mode="before")
    @classmethod
    def normalize_message(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value


class SendMessageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    content: str = Field(min_length=1, max_length=MAX_TEXT_CHARS_PER_MESSAGE)

    @field_validator("content", mode="before")
    @classmethod
    def normalize_content(cls, value):
        if isinstance(value, str):
            return value.strip()
        return value


class AssistantMessageResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role: Literal["assistant"]
    content: str = Field(min_length=1)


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


class ConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: Literal["user", "assistant"]
    content: str
    status: Literal["completed", "cancelled"]
    artifact: ItineraryPreviewArtifact | None = None
    created_at: datetime


class MessagePageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    items: list[MessageResponse]
    has_more: bool
    next_cursor: str | None


class CancelRunResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    run_id: uuid.UUID
    status: Literal[
        "cancel_requested",
        "running",
        "completed",
        "failed",
        "cancelled",
        "max_steps_reached",
        "interrupted",
    ]

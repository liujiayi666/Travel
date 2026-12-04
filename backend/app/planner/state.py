from typing import NotRequired, TypedDict

from app.planner.models import TravelRequestDraft


class TravelState(TypedDict):
    user_message: str
    request_draft: NotRequired[TravelRequestDraft]

import base64
import json
import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

MAX_CURSOR_LENGTH = 512


class InvalidMessageCursorError(ValueError):
    pass


class MessageCursor(BaseModel):
    model_config = ConfigDict(extra="forbid")

    version: Literal[1]
    conversation_id: uuid.UUID
    created_at: datetime
    message_id: uuid.UUID

    @field_validator("created_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("cursor timestamp must include a timezone")
        return value


def encode_message_cursor(cursor: MessageCursor) -> str:
    payload = cursor.model_dump_json().encode("utf-8")
    return base64.urlsafe_b64encode(payload).decode("ascii").rstrip("=")


def decode_message_cursor(
    encoded: str,
    *,
    conversation_id: uuid.UUID,
) -> MessageCursor:
    if not encoded or len(encoded) > MAX_CURSOR_LENGTH:
        raise InvalidMessageCursorError() from None

    try:
        padding = "=" * (-len(encoded) % 4)
        payload = base64.b64decode(
            f"{encoded}{padding}",
            altchars=b"-_",
            validate=True,
        )
        cursor = MessageCursor.model_validate_json(payload)
    except (ValueError, UnicodeDecodeError, json.JSONDecodeError, ValidationError):
        raise InvalidMessageCursorError() from None

    if cursor.conversation_id != conversation_id:
        raise InvalidMessageCursorError() from None

    return cursor

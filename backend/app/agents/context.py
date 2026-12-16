from dataclasses import dataclass
from datetime import datetime
from uuid import UUID
from zoneinfo import ZoneInfo


@dataclass(frozen=True, slots=True)
class AgentRuntimeContext:
    user_id: UUID
    conversation_id: UUID
    current_time: datetime
    timezone: str

    def __post_init__(self) -> None:
        if self.current_time.tzinfo is None:
            raise ValueError("current_time must be timezone-aware")

        try:
            ZoneInfo(self.timezone)
        except (KeyError, ValueError) as exc:
            raise ValueError(f"Invalid timezone: {self.timezone}") from exc

    @property
    def timezone_info(self) -> ZoneInfo:
        return ZoneInfo(self.timezone)

    @property
    def local_time(self) -> datetime:
        return self.current_time.astimezone(self.timezone_info)

    @property
    def current_date(self) -> str:
        return self.local_time.date().isoformat()

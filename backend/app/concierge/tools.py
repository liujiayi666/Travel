import json
from typing import Literal

from langchain_core.tools import tool
from pydantic import BaseModel, ConfigDict, Field


class TripBudgetQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    days: int = Field(ge=1, le=30)
    travelers: int = Field(ge=1, le=20)
    daily_budget_per_person: int = Field(ge=1, le=1_000_000)
    currency: Literal["CNY", "USD", "JPY"] = "CNY"


@tool(args_schema=TripBudgetQuery)
def estimate_trip_budget(
    days: int,
    travelers: int,
    daily_budget_per_person: int,
    currency: Literal["CNY", "USD", "JPY"] = "CNY",
) -> str:
    """Estimate the total trip budget from days, travelers and daily budget."""
    total = days * travelers * daily_budget_per_person
    return json.dumps(
        {
            "days": days,
            "travelers": travelers,
            "daily_budget_per_person": daily_budget_per_person,
            "total": total,
            "currency": currency,
        },
        ensure_ascii=False,
        separators=(",", ":"),
    )


CONCIERGE_TOOLS = (estimate_trip_budget,)

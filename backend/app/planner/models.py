from datetime import date
from decimal import Decimal
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

TravelStyle = Literal["relaxed", "balanced", "intensive"]

MIN_TRIP_DAYS = 1
MAX_TRIP_DAYS = 30
MIN_TRAVELERS = 2
MAX_TRAVELERS = 5
MAX_ACTIVITIES_PER_DAY = 8
MIN_ACTIVITIES_PER_DAY = 1

# Provider 返回的原始候选仍要有安全上限，但它不是业务上限。
# 业务上限由 G4 validation.py 判定，这样 9 个活动可以进入有限修复。
MAX_RAW_ACTIVITIES_PER_DAY = 50
MAX_DAY_COST_ITEMS = 10
MAX_PLAN_COST_ITEMS = MAX_TRIP_DAYS * MAX_DAY_COST_ITEMS
MAX_PLANNING_NOTES_PER_DAY = 5
MAX_ASSEMBLED_PLANNING_NOTES = MAX_TRIP_DAYS * MAX_PLANNING_NOTES_PER_DAY + 1

PlannerStatus = Literal["needs_clarification", "request_ready"]

ItineraryTime = Literal["morning", "afternoon", "evening", "flexible"]
BudgetScope = Literal["total", "per_person"]
BudgetInclusion = Literal[
    "round_trip_transport",
    "accommodation",
    "meals",
    "local_transport",
    "activities",
]
CostCategory = Literal[
    "transport",  # 交通
    "round_trip_transport",  # 跨城往返交通
    "accommodation",  # 住宿
    "meals",  # 进餐
    "activities",  # 活动
    "other",  # 其他
]
_CURRENCY_ALIASES = {
    "cny": "CNY",
    "rmb": "CNY",
    "人民币": "CNY",
    "元": "CNY",
    "usd": "USD",
    "dollar": "USD",
    "dollars": "USD",
    "美元": "USD",
    "美金": "USD",
    "eur": "EUR",
    "euro": "EUR",
    "euros": "EUR",
    "欧元": "EUR",
    "gbp": "GBP",
    "pound": "GBP",
    "pounds": "GBP",
    "英镑": "GBP",
    "jpy": "JPY",
    "yen": "JPY",
    "日元": "JPY",
    "hkd": "HKD",
    "港币": "HKD",
}


class DomainModel(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class TravelRequestDraft(DomainModel):
    destination: str | None = Field(default=None, max_length=120)
    destination_ambiguous: bool = False

    days: int | None = None
    travelers: int | None = None
    budget: Decimal | None = Field(
        default=None,
        description=(
            "The numeric budget as stated. Keep the per-person amount when "
            "budget_scope is per_person, and the whole-party total when budget_scope is total."
        ),
    )
    budget_scope: BudgetScope | None = Field(
        default=None,
        description=(
            "Set total when the budget covers the whole party (例如 一共/总共/两人合计), "
            "per_person when it is per person (例如 每人/人均), and null when unclear."
        ),
    )
    budget_includes: tuple[BudgetInclusion, ...] = Field(
        default=(),
        description=(
            "Cost categories the user explicitly says the budget must include. "
            "For example, '包含往返住宿' means ['round_trip_transport', 'accommodation']. "
            "Leave empty when inclusion is not explicitly stated."
        ),
    )
    currency: str | None = Field(default=None, max_length=8)

    departure_city: str | None = Field(default=None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None

    interests: tuple[str, ...] = Field(default=(), max_length=20)
    must_visit: tuple[str, ...] = Field(default=(), max_length=20)
    travel_style: TravelStyle | None = None
    accommodation_preference: str | None = Field(default=None, max_length=500)
    transportation_preference: str | None = Field(default=None, max_length=500)

    @field_validator(
        "destination",
        "departure_city",
        "accommodation_preference",
        "transportation_preference",
        mode="before",
    )
    @classmethod
    def normalize_optional_text(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = value.strip()
        return normalized or None

    @field_validator("currency", mode="before")
    @classmethod
    def normalize_currency(cls, value: object) -> object:
        if not isinstance(value, str):
            return value
        normalized = " ".join(value.split()).casefold()
        if not normalized:
            return None
        return _CURRENCY_ALIASES.get(normalized, normalized.upper())

    @field_validator("interests", "must_visit", mode="after")
    @classmethod
    def normalize_text_lists(
        cls,
        value: tuple[str, ...],
    ) -> tuple[str, ...]:
        normalized = (item.strip() for item in value)
        return tuple(dict.fromkeys(item for item in normalized if item))

    @field_validator("budget_includes", mode="after")
    @classmethod
    def normalize_budget_includes(
        cls,
        value: tuple[BudgetInclusion, ...],
    ) -> tuple[BudgetInclusion, ...]:
        return tuple(dict.fromkeys(value))


class PlannerScopeDecision(DomainModel):
    is_travel_planning: bool


class RequestAssumption(DomainModel):
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)


class TravelRequest(DomainModel):
    destination: str = Field(min_length=1, max_length=120)

    days: int = Field(ge=MIN_TRIP_DAYS, le=MAX_TRIP_DAYS)
    travelers: int = Field(ge=MIN_TRAVELERS, le=MAX_TRAVELERS)
    budget: Decimal | None = Field(default=None, gt=0)
    currency: str | None = Field(
        default=None,
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )
    budget_includes: tuple[BudgetInclusion, ...] = ()

    departure_city: str | None = Field(default=None, max_length=120)
    start_date: date | None = None
    end_date: date | None = None

    interests: tuple[str, ...] = Field(default=(), max_length=20)
    must_visit: tuple[str, ...] = Field(default=(), max_length=20)
    travel_style: TravelStyle
    accommodation_preference: str | None = Field(default=None, max_length=500)
    transportation_preference: str | None = Field(default=None, max_length=500)

    @model_validator(mode="after")
    def validate_request_invariants(self) -> Self:
        if (
            self.start_date is not None
            and self.end_date is not None
            and self.end_date < self.start_date
        ):
            raise ValueError("end_date must not be earlier than start_date")

        if self.end_date is not None and self.start_date is None:
            raise ValueError("start_date is required when end_date is provided")

        if (
            self.start_date is not None
            and self.end_date is not None
            and (self.end_date - self.start_date).days + 1 != self.days
        ):
            raise ValueError("days must match the explicit date range")

        if self.budget is not None and self.currency is None:
            raise ValueError("currency is required when budget is provided")

        return self


class ValidationIssue(DomainModel):
    code: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=500)


class RequirementGateResult(DomainModel):
    request: TravelRequest | None
    assumptions: tuple[RequestAssumption, ...]
    warnings: tuple[ValidationIssue, ...]
    issues: tuple[ValidationIssue, ...]
    clarification_question: str | None
    status: PlannerStatus


class ItineraryActivity(DomainModel):
    title: str = Field(min_length=1, max_length=160)
    description: str = Field(min_length=1, max_length=1000)
    location: str | None = Field(default=None, max_length=200)
    time_of_day: ItineraryTime


# 一天的活动
class ItineraryDay(DomainModel):
    day_number: int = Field(ge=1, le=MAX_TRIP_DAYS)
    itinerary_date: date | None = None
    title: str = Field(min_length=1, max_length=160)
    activities: tuple[ItineraryActivity, ...] = Field(
        max_length=MAX_RAW_ACTIVITIES_PER_DAY,
    )
    notes: tuple[str, ...] = Field(default=(), max_length=5)


class CostItem(DomainModel):
    category: CostCategory
    label: str = Field(min_length=1, max_length=160)
    amount: Decimal = Field(
        ge=0,
        max_digits=14,
        decimal_places=2,
    )
    basis: str = Field(min_length=1, max_length=500)


class DayPlanDraft(DomainModel):
    title: str = Field(min_length=1, max_length=160)
    activities: tuple[ItineraryActivity, ...] = Field(
        max_length=MAX_RAW_ACTIVITIES_PER_DAY,
    )
    cost_items: tuple[CostItem, ...] = Field(
        max_length=MAX_DAY_COST_ITEMS,
    )
    planning_notes: tuple[str, ...] = Field(
        default=(),
        max_length=MAX_PLANNING_NOTES_PER_DAY,
    )


class TravelPlan(DomainModel):
    title: str = Field(min_length=1, max_length=160)
    summary: str = Field(min_length=1, max_length=2000)
    currency: str = Field(
        min_length=3,
        max_length=3,
        pattern=r"^[A-Z]{3}$",
    )
    days: tuple[ItineraryDay, ...] = Field(
        min_length=1,
        max_length=MAX_TRIP_DAYS,
    )
    cost_items: tuple[CostItem, ...] = Field(
        max_length=MAX_PLAN_COST_ITEMS,
    )
    planning_notes: tuple[str, ...] = Field(
        default=(),
        max_length=MAX_ASSEMBLED_PLANNING_NOTES,
    )
    estimated_total: Decimal = Field(ge=0)

    @model_validator(mode="after")
    def require_consecutive_day_numbers(self) -> Self:
        actual = tuple(day.day_number for day in self.days)
        expected = tuple(range(1, len(self.days) + 1))
        if actual != expected:
            raise ValueError("itinerary day numbers must be consecutive and start at 1")
        return self

from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.planner.models import TravelPlanDraft


def make_plan_payload(
    *,
    day_numbers: tuple[int, ...] = (1, 2),
    amount: int = 800,
) -> dict[str, object]:
    return {
        "title": "里斯本历史建筑两日计划",
        "summary": "以历史建筑和贝伦塔为核心的候选计划。",
        "currency": " cny ",
        "days": [
            {
                "day_number": day_number,
                "title": f"第 {day_number} 天",
                "activities": [
                    {
                        "title": "老城步行",
                        "description": "安排老城历史建筑步行。",
                        "location": "阿尔法玛",
                        "time_of_day": "morning",
                    }
                ],
            }
            for day_number in day_numbers
        ],
        "cost_items": [
            {
                "category": "activities",
                "label": "活动费用估算",
                "amount": amount,
                "basis": "根据一般活动支出估算。",
            }
        ],
        "planning_notes": ["价格均为估算，未查询实时票价。"],
    }


def test_plan_draft_normalizes_currency_and_accepts_structured_costs() -> None:
    plan = TravelPlanDraft.model_validate(make_plan_payload())

    assert plan.currency == "CNY"
    assert tuple(day.day_number for day in plan.days) == (1, 2)
    assert plan.cost_items[0].amount == Decimal(800)


def test_plan_draft_rejects_non_consecutive_day_numbers() -> None:
    with pytest.raises(
        ValidationError,
        match="day numbers must be consecutive",
    ):
        TravelPlanDraft.model_validate(make_plan_payload(day_numbers=(1, 3)))


def test_plan_draft_rejects_negative_cost_amount() -> None:
    with pytest.raises(ValidationError):
        TravelPlanDraft.model_validate(make_plan_payload(amount=-1))

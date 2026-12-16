from decimal import Decimal

from app.agents.planner.models import DayPlanDraft


def make_day_plan_payload(
    *,
    amount: int = 800,
    activity_count: int = 1,
) -> dict[str, object]:
    return {
        "title": "里斯本历史建筑一日计划",
        "activities": [
            {
                "title": f"活动 {index}",
                "description": "安排老城历史建筑步行。",
                "location": "阿尔法玛",
                "time_of_day": "morning",
            }
            for index in range(1, activity_count + 1)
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


def test_day_plan_accepts_structured_activities_and_costs() -> None:
    day_plan = DayPlanDraft.model_validate(make_day_plan_payload())

    assert len(day_plan.activities) == 1
    assert day_plan.cost_items[0].amount == Decimal(800)
    assert not hasattr(day_plan, "day_number")
    assert not hasattr(day_plan, "currency")


def test_day_plan_allows_empty_activity_list_for_deterministic_repair() -> None:
    day_plan = DayPlanDraft.model_validate(make_day_plan_payload(activity_count=0))

    assert day_plan.activities == ()

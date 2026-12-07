from pathlib import Path

import pytest

from app.planner.config import PlannerSettings

DEPLOY_ENV_DIR = Path(__file__).resolve().parents[2] / "deploy" / "env"


@pytest.mark.parametrize(
    "path",
    sorted(DEPLOY_ENV_DIR.glob("*.env.example")),
    ids=lambda path: path.name,
)
def test_deepseek_output_limit_covers_planner_budgets(path: Path) -> None:
    values: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key] = value

    configured = int(values["DEEPSEEK_MAX_TOKEN"])
    planner = PlannerSettings()

    assert configured >= planner.output_token_limit("analyze_requirements")
    assert configured >= planner.output_token_limit("plan_day")

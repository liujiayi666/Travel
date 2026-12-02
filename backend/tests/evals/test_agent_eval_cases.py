import pytest

from tests.evals.dataset import AGENT_EVAL_CASES
from tests.evals.harness import (
    EvalCase,
    format_eval_line,
    grade_eval,
    run_eval_case,
)
from tests.evals.report import record_eval_metrics


@pytest.mark.parametrize(
    "case",
    AGENT_EVAL_CASES,
    ids=lambda case: case.case_id,
)
@pytest.mark.anyio
async def test_agent_eval_case(case: EvalCase) -> None:
    observation = await run_eval_case(case)
    print(format_eval_line(case.case_id, observation))
    record_eval_metrics(
        case.case_id,
        tokens=observation.usage.total_tokens,
        estimated_cost_usd=observation.estimated_cost_usd,
        provider_calls=observation.provider_calls,
        tool_calls=len(observation.tool_calls),
    )
    grade_eval(case, observation)

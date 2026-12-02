import json
from decimal import Decimal
from pathlib import Path

from tests.evals import report
from tests.evals.dataset import EvalCaseId


def test_report_writes_json_and_html(tmp_path: Path) -> None:
    case_id = EvalCaseId.DIRECT_ANSWER.value
    report.record_eval_metrics(
        case_id,
        tokens=16,
        estimated_cost_usd=Decimal("0.00002"),
        provider_calls=1,
        tool_calls=0,
    )

    output_path = tmp_path / "report.json"
    report_data = report.write_report(
        output_path,
        [
            report.EvalTestRecord(
                nodeid=f"tests/evals/test_agent_eval_cases.py::test_agent_eval_case[{case_id}]",
                status="passed",
                duration_ms=12,
            )
        ],
    )

    persisted = json.loads(output_path.read_text(encoding="utf-8"))
    html = output_path.with_suffix(".html").read_text(encoding="utf-8")

    assert report_data["score_definition"] == "deterministic_eval_pass_rate"
    assert persisted["summary"]["pass_rate"] == 1.0
    assert persisted["cases"][0]["category"] == "task_correctness"
    assert persisted["cases"][0]["tokens"] == 16
    assert "Travel Copilot Agent Eval" in html
    assert case_id in html

from pathlib import Path
from typing import cast

import pytest

from tests.evals import report

_EVALS_DIR = Path(__file__).resolve().parent
_REPORT_EXCLUDED_FILES = frozenset(
    {
        "test_eval_catalog.py",
        "test_report.py",
    }
)
_results: dict[str, dict[str, object]] = {}


def pytest_addoption(parser: pytest.Parser) -> None:
    group = parser.getgroup("agent-eval")
    group.addoption(
        "--agent-eval-report",
        action="store",
        default=None,
        metavar="PATH",
        help="Write deterministic Agent Eval JSON and HTML reports.",
    )


def pytest_sessionstart(session: pytest.Session) -> None:
    del session
    _results.clear()
    report.reset_report_state()


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(
    item: pytest.Item,
    call: pytest.CallInfo[None],
):
    del call
    outcome = yield
    test_report = outcome.get_result()
    item_path = Path(str(item.path)).resolve()

    if item_path.parent != _EVALS_DIR or item_path.name in _REPORT_EXCLUDED_FILES:
        return

    result = _results.setdefault(
        item.nodeid,
        {
            "status": "passed",
            "duration_ms": 0,
        },
    )
    current_duration = result["duration_ms"]
    if not isinstance(current_duration, int):
        raise TypeError("Eval duration must be an integer")
    result["duration_ms"] = current_duration + round(test_report.duration * 1_000)

    if test_report.failed:
        result["status"] = "failed"
    elif test_report.skipped and result["status"] != "failed":
        result["status"] = "skipped"


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    del exitstatus
    raw_path = session.config.getoption("--agent-eval-report")
    if raw_path is None:
        return

    records: list[report.EvalTestRecord] = []
    for nodeid, result in _results.items():
        duration_ms = result["duration_ms"]
        if not isinstance(duration_ms, int):
            raise TypeError("Eval duration must be an integer")
        records.append(
            report.EvalTestRecord(
                nodeid=nodeid,
                status=cast(report.EvalStatus, result["status"]),
                duration_ms=duration_ms,
            )
        )
    output_path = Path(raw_path)
    report_data = report.write_report(output_path, records)
    summary = report_data["summary"]

    terminal = session.config.pluginmanager.get_plugin("terminalreporter")
    if terminal is not None and isinstance(summary, dict):
        terminal.write_sep("=", "Agent Eval Report")
        terminal.write_line(
            "pass_rate={:.1%} passed={}/{} tokens={} cost_usd={} p95={}ms".format(
                float(summary["pass_rate"]),
                summary["passed"],
                summary["total"],
                summary["tokens"],
                summary["estimated_cost_usd"],
                summary["duration_ms_p95"],
            )
        )
        terminal.write_line(f"json={output_path.resolve()}")
        terminal.write_line(f"html={output_path.with_suffix('.html').resolve()}")

import json
import math
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from html import escape
from pathlib import Path
from typing import Literal

from tests.evals.dataset import get_eval_case

EvalStatus = Literal["passed", "failed", "skipped"]


@dataclass(frozen=True, slots=True)
class EvalMetrics:
    tokens: int = 0
    estimated_cost_usd: Decimal = Decimal(0)
    provider_calls: int = 0
    tool_calls: int = 0


@dataclass(frozen=True, slots=True)
class EvalTestRecord:
    nodeid: str
    status: EvalStatus
    duration_ms: int


_metrics_by_case: dict[str, EvalMetrics] = {}


def reset_report_state() -> None:
    _metrics_by_case.clear()


def record_eval_metrics(
    case_id: str,
    *,
    tokens: int,
    estimated_cost_usd: Decimal,
    provider_calls: int,
    tool_calls: int,
) -> None:
    if min(tokens, provider_calls, tool_calls) < 0:
        raise ValueError("eval metrics must not be negative")
    if estimated_cost_usd < 0:
        raise ValueError("estimated cost must not be negative")

    _metrics_by_case[case_id] = EvalMetrics(
        tokens=tokens,
        estimated_cost_usd=estimated_cost_usd,
        provider_calls=provider_calls,
        tool_calls=tool_calls,
    )


def write_report(
    output_path: Path,
    records: list[EvalTestRecord],
) -> dict[str, object]:
    report = _build_report(records)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(
            report,
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    output_path.with_suffix(".html").write_text(
        _render_html(report),
        encoding="utf-8",
    )
    return report


def _build_report(records: list[EvalTestRecord]) -> dict[str, object]:
    cases: list[dict[str, object]] = []

    for record in sorted(records, key=lambda item: item.nodeid):
        case_id = _case_id_from_nodeid(record.nodeid)
        metrics = _metrics_by_case.get(case_id, EvalMetrics())
        definition = get_eval_case(case_id)
        cases.append(
            {
                "id": case_id,
                "title": definition.title if definition is not None else case_id,
                "category": (
                    definition.category.value if definition is not None else "uncategorized"
                ),
                "layer": definition.layer.value if definition is not None else "unknown",
                "status": record.status,
                "duration_ms": record.duration_ms,
                "tokens": metrics.tokens,
                "estimated_cost_usd": str(metrics.estimated_cost_usd),
                "provider_calls": metrics.provider_calls,
                "tool_calls": metrics.tool_calls,
            }
        )

    executed = [case for case in cases if case["status"] in {"passed", "failed"}]
    passed = sum(case["status"] == "passed" for case in cases)
    failed = sum(case["status"] == "failed" for case in cases)
    skipped = sum(case["status"] == "skipped" for case in cases)
    durations = sorted(_integer_metric(case["duration_ms"]) for case in cases)
    total_duration_ms = sum(durations)

    return {
        "schema_version": 1,
        "generated_at": datetime.now(UTC).isoformat(),
        "score_definition": "deterministic_eval_pass_rate",
        "summary": {
            "total": len(cases),
            "passed": passed,
            "failed": failed,
            "skipped": skipped,
            "pass_rate": _rate(passed, len(executed)),
            "tokens": sum(_integer_metric(case["tokens"]) for case in cases),
            "estimated_cost_usd": str(
                sum(
                    (Decimal(str(case["estimated_cost_usd"])) for case in cases),
                    start=Decimal(0),
                )
            ),
            "provider_calls": sum(_integer_metric(case["provider_calls"]) for case in cases),
            "tool_calls": sum(_integer_metric(case["tool_calls"]) for case in cases),
            "duration_ms_total": total_duration_ms,
            "duration_ms_average": round(total_duration_ms / len(cases)) if cases else 0,
            "duration_ms_p95": _percentile_95(durations),
        },
        "categories": _category_summaries(cases),
        "cases": cases,
    }


def _integer_metric(value: object) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value)
    raise TypeError("Eval metric must be an integer or numeric string")


def _category_summaries(
    cases: list[dict[str, object]],
) -> list[dict[str, object]]:
    names = sorted({str(case["category"]) for case in cases})
    summaries: list[dict[str, object]] = []

    for name in names:
        category_cases = [case for case in cases if case["category"] == name]
        executed = [case for case in category_cases if case["status"] in {"passed", "failed"}]
        passed = sum(case["status"] == "passed" for case in category_cases)
        summaries.append(
            {
                "name": name,
                "total": len(category_cases),
                "passed": passed,
                "failed": sum(case["status"] == "failed" for case in category_cases),
                "pass_rate": _rate(passed, len(executed)),
            }
        )

    return summaries


def _case_id_from_nodeid(nodeid: str) -> str:
    name = nodeid.rsplit("::", maxsplit=1)[-1]
    if name.endswith("]") and "[" in name:
        return name.rsplit("[", maxsplit=1)[-1][:-1]
    return name.removeprefix("test_")


def _rate(passed: int, total: int) -> float:
    return round(passed / total, 4) if total else 0.0


def _percentile_95(durations: list[int]) -> int:
    if not durations:
        return 0
    index = max(0, math.ceil(len(durations) * 0.95) - 1)
    return durations[index]


def _render_html(report: dict[str, object]) -> str:
    summary = report["summary"]
    categories = report["categories"]
    cases = report["cases"]

    if not isinstance(summary, dict):
        raise TypeError("invalid report summary")
    if not isinstance(categories, list):
        raise TypeError("invalid report categories")
    if not isinstance(cases, list):
        raise TypeError("invalid report cases")

    pass_rate = float(summary["pass_rate"]) * 100
    category_rows = "".join(_render_category_row(category) for category in categories)
    case_rows = "".join(_render_case_row(case) for case in cases)

    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Travel Copilot Agent Eval Report</title>
  <style>
    :root {{
      color-scheme: light;
      --bg: #f5f7f4;
      --card: #fff;
      --ink: #18221c;
      --muted: #66736a;
      --line: #dfe6e0;
      --green: #176b4d;
      --green-soft: #e6f3ec;
      --red: #a33a32;
      --red-soft: #f9e8e6;
      --amber: #8a5a13;
      --amber-soft: #fbf0d9;
    }}
    * {{ box-sizing: border-box; }}
    body {{
      margin: 0;
      background: var(--bg);
      color: var(--ink);
      font: 14px/1.55 -apple-system, "PingFang SC", "Segoe UI", sans-serif;
    }}
    main {{ max-width: 1120px; margin: 0 auto; padding: 36px 20px 72px; }}
    h1 {{ margin: 0 0 4px; font-size: 25px; }}
    .sub {{ margin: 0 0 28px; color: var(--muted); }}
    .metrics {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(165px, 1fr));
      gap: 12px;
      margin-bottom: 24px;
    }}
    .metric, section {{
      background: var(--card);
      border: 1px solid var(--line);
      border-radius: 12px;
    }}
    .metric {{ padding: 16px; }}
    .metric span {{ display: block; color: var(--muted); font-size: 12px; }}
    .metric strong {{ display: block; margin-top: 4px; font-size: 24px; }}
    section {{ padding: 18px; margin-bottom: 18px; overflow: auto; }}
    h2 {{ margin: 0 0 14px; font-size: 17px; }}
    table {{ width: 100%; border-collapse: collapse; }}
    .cases-table {{
      table-layout: fixed;
      min-width: 960px;
    }}
    .cases-table th:nth-child(1) {{ width: 27%; }}
    .cases-table th:nth-child(2) {{ width: 16%; }}
    .cases-table th:nth-child(3) {{ width: 8%; }}
    .cases-table th:nth-child(4) {{ width: 9%; }}
    .cases-table th:nth-child(5) {{ width: 7%; }}
    .cases-table th:nth-child(6) {{ width: 11%; }}
    .cases-table th:nth-child(7) {{ width: 11%; }}
    .cases-table th:nth-child(8) {{ width: 11%; }}
    th, td {{
      padding: 10px 8px;
      border-bottom: 1px solid var(--line);
      text-align: left;
      vertical-align: middle;
    }}
    th {{ color: var(--muted); font-size: 12px; font-weight: 600; }}
    tbody tr:last-child td {{ border-bottom: 0; }}
    code {{ font: 12px/1.4 ui-monospace, Menlo, monospace; }}
    .status {{
      display: inline-block;
      min-width: 64px;
      padding: 3px 8px;
      border-radius: 999px;
      text-align: center;
      font-size: 12px;
      font-weight: 650;
    }}
    .passed {{ color: var(--green); background: var(--green-soft); }}
    .failed {{ color: var(--red); background: var(--red-soft); }}
    .skipped {{ color: var(--amber); background: var(--amber-soft); }}
    .bar {{
      width: 100%;
      height: 7px;
      margin-top: 6px;
      background: var(--line);
      border-radius: 999px;
      overflow: hidden;
    }}
    .bar > i {{
      display: block;
      height: 100%;
      background: var(--green);
      border-radius: inherit;
    }}
    .note {{
      margin-top: 18px;
      color: var(--muted);
      font-size: 12px;
    }}
    .case-title {{
      margin-top: 2px;
      color: var(--muted);
      font-size: 12px;
    }}
    .cases-table code,
    .case-title {{
      overflow-wrap: anywhere;
    }}
  </style>
</head>
<body>
<main>
  <h1>Travel Copilot Agent Eval</h1>
  <p class="sub">Deterministic suite · no live Provider/MCP calls · generated {escape(str(report["generated_at"]))}</p>
  <div class="metrics">
    <div class="metric"><span>Eval pass rate</span><strong>{pass_rate:.1f}%</strong></div>
    <div class="metric"><span>Cases</span><strong>{summary["passed"]}/{summary["total"]}</strong></div>
    <div class="metric"><span>Tokens</span><strong>{summary["tokens"]}</strong></div>
    <div class="metric"><span>Estimated cost</span><strong>${Decimal(str(summary["estimated_cost_usd"])):.8f}</strong></div>
    <div class="metric"><span>P95 runtime</span><strong>{summary["duration_ms_p95"]} ms</strong></div>
  </div>
  <section>
    <h2>Capability scores</h2>
    <table>
      <thead><tr><th>Category</th><th>Pass rate</th><th>Passed</th><th>Failed</th><th>Total</th></tr></thead>
      <tbody>{category_rows}</tbody>
    </table>
  </section>
  <section>
    <h2>Cases</h2>
    <table class="cases-table">
      <thead><tr><th>Case</th><th>Category</th><th>Layer</th><th>Status</th><th>Tokens</th><th>Cost</th><th>Provider / Tool calls</th><th>Runtime</th></tr></thead>
      <tbody>{case_rows}</tbody>
    </table>
  </section>
  <p class="note">Pass rate measures deterministic contract compliance, not live model answer quality. Real Gemini and Amap smoke tests remain separate.</p>
</main>
</body>
</html>
"""


def _render_category_row(category: object) -> str:
    if not isinstance(category, dict):
        raise TypeError("invalid category")
    pass_rate = float(category["pass_rate"]) * 100
    return f"""<tr>
  <td><code>{escape(str(category["name"]))}</code><div class="bar"><i style="width:{pass_rate:.1f}%"></i></div></td>
  <td>{pass_rate:.1f}%</td>
  <td>{category["passed"]}</td>
  <td>{category["failed"]}</td>
  <td>{category["total"]}</td>
</tr>"""


def _render_case_row(case: object) -> str:
    if not isinstance(case, dict):
        raise TypeError("invalid case")
    status = str(case["status"])
    return f"""<tr>
  <td><code>{escape(str(case["id"]))}</code><div class="case-title">{escape(str(case["title"]))}</div></td>
  <td>{escape(str(case["category"]))}</td>
  <td>{escape(str(case["layer"]))}</td>
  <td><span class="status {escape(status)}">{escape(status)}</span></td>
  <td>{case["tokens"]}</td>
  <td>${Decimal(str(case["estimated_cost_usd"])):.8f}</td>
  <td>{case["provider_calls"]} / {case["tool_calls"]}</td>
  <td>{case["duration_ms"]} ms</td>
</tr>"""

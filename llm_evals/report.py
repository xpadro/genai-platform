"""Step 2b of the harness: the report.

Aggregates per-case grades into metrics. Honest denominator: field accuracy is computed ONLY
over graded cases; ungraded cases (parse_error / sut_error) are reported separately as counts,
never hidden and never mixed into the field metric.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path


def build_report(grades: list[dict], fields: list[str]) -> dict:
    """Pure aggregation: grades -> report dict. No I/O.

    `fields` comes from the task (task.FIELDS): with 0 graded cases every field is still
    listed, as None (unmeasured), never 0.0 (measured and terrible).
    """
    outcomes = Counter(g["outcome"] for g in grades)
    graded = [g for g in grades if g["outcome"] == "graded"]

    field_accuracy: dict[str, float | None] = {}
    for field in fields:
        if not graded:
            field_accuracy[field] = None
        else:
            correct = sum(1 for g in graded if g["fields"].get(field) is True)
            field_accuracy[field] = correct / len(graded)

    return {
        "summary": {
            "n_total": len(grades),
            "n_graded": len(graded),
            "outcomes": dict(outcomes),
            "field_accuracy": field_accuracy,
        },
        # Per-case table: which cases failed (go read their response) and per-case diffs across runs.
        "cases": grades,
    }


def write_report(report: dict, run_dir: Path) -> Path:
    path = run_dir / "report.json"
    path.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    return path


def print_report(report: dict) -> None:
    s = report["summary"]
    print(f"Total cases: {s['n_total']}")
    print(f"Graded cases: {s['n_graded']}")
    print("Outcomes breakdown:")
    for outcome, count in s["outcomes"].items():
        print(f"  {outcome}: {count}")
    print("Field accuracy:")
    for field, accuracy in s["field_accuracy"].items():
        accuracy_str = f"{accuracy:.2%}" if accuracy is not None else "n/a"
        print(f"  {field}: {accuracy_str}")

"""Step 2 of the harness: grade.

Reads a frozen run folder (traces.jsonl + meta.json, written by runner.generate) and grades
every trace. Nothing is generated here, so a run can be re-graded as often as needed at no
API cost (except the judge, if the task uses one).

The harness decides the OUTCOME of each trace; the task only judges the CONTENT:

    status != "ok"            -> {"outcome": "sut_error", "status": ...}
    response isn't JSON       -> {"outcome": "parse_error"}
    otherwise                 -> {"outcome": "graded", "fields": task.grade(response, golden, judge)}

A bad SUT gives a grade, never a crash.
"""

from __future__ import annotations

import json
from pathlib import Path
from types import ModuleType

from llm_client import LLMClient


def load_traces(run_dir: Path) -> list[dict]:
    """The frozen traces of a run, one per line, exactly as runner.generate wrote them."""
    lines = (run_dir / "traces.jsonl").read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines]


def grade_traces(traces: list[dict], task: ModuleType, judge: LLMClient) -> list[dict]:
    unlabeled = [t["case_id"] for t in traces if t["golden"] is None]
    if unlabeled:
        # An unlabeled run (an error-analysis sample) must not produce a plausible report.
        raise ValueError(f"{len(unlabeled)} traces have no golden: this run can't be graded")
    return [grade_trace(trace, task, judge) for trace in traces]


def grade_trace(trace: dict, task: ModuleType, judge: LLMClient) -> dict:
    case_id = trace["case_id"]
    if trace["status"] != "ok":
        return {"case_id": case_id, "outcome": "sut_error", "status": trace["status"]}
    try:
        response = json.loads(trace["response"])
    except json.JSONDecodeError:
        return {"case_id": case_id, "outcome": "parse_error"}
    return {"case_id": case_id, "outcome": "graded", "fields": task.grade(response, trace["golden"], judge)}

"""Task: changelog — the task's plugin for the harness (llm_evals).

Stage 2 of the chain: from the commits of one release and the metadata stage 1 extracted for each
(type, scope, breaking_change, issues), write release notes grouped by area, with a final section
of breaking changes. Rules: spec/rules.md. Golden: datasets/golden_v1.jsonl, derived from the
commit-extraction golden by build_golden.py.

Two ways to evaluate it (the only difference is where each commit's metadata comes from):
- output eval: the golden metadata (the ideal stage-1 output) → is stage 2 right on its own?
- system eval (--upstream-run <run_id>): what a real stage-1 run produced → is the chain right?
The expected facts always come from the golden, so a stage-1 error shows up as a failure.

Rubric, code-graded criteria (FIELDS). Judge-graded criteria about the text (effect for the user,
main change, nothing invented) are added in Phase 5, after reading real outputs.
"""

from __future__ import annotations

import json
from pathlib import Path

from llm_client import LLMClient

TASK_DIR = Path(__file__).resolve().parent
RULES_PATH = TASK_DIR / "spec" / "rules.md"
UPSTREAM_TASK = "commit_extraction"

ENTRY_MAX_WORDS = 25
IMPACT_MAX_WORDS = 40

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "areas": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "area": {"type": "string"},
                    "entries": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "case_id": {"type": "string"},
                                "text": {"type": "string"},
                                "issues": {"type": "array", "items": {"type": "string"}},
                            },
                            "required": ["case_id", "text", "issues"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["area", "entries"],
                "additionalProperties": False,
            },
        },
        "breaking_changes": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"case_id": {"type": "string"}, "impact": {"type": "string"}},
                "required": ["case_id", "impact"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["areas", "breaking_changes"],
    "additionalProperties": False,
}

# One binary criterion per field (pass-all + per-criterion breakdown, no weights).
FIELDS = ["inclusion", "areas", "breaking", "issues", "length"]


def prepare_input(case, upstream_traces: dict | None = None) -> str:
    """Build the message stage 2 receives: a JSON string in the input format of spec/rules.md
    ({"project", "commits": [{"case_id", "commit_text", "metadata"}]}; examples in tasks/README.md).
    
    - Output eval (upstream_traces is None): metadata = the golden metadata already in the case
      (case.input["commits"][i]["metadata"]).
    
    - System eval: metadata = what stage 1 answered for that commit, i.e. json.loads of
      upstream_traces[case_id]["response"]. A commit whose stage-1 trace isn't usable (status != "ok"
      or a response that doesn't parse) does NOT reach stage 2: leave it out of the message.
      It stays in the expected facts (case.golden), so the inclusion criterion fails and the
      attribution points to stage 1.
    
    Stage 2 must never see the trace's "golden" field (it would hide stage-1 errors).
    """
    if upstream_traces is None:
        return json.dumps({"project": case.input["project"], "commits": case.input["commits"]})

    commits = []
    for commit in case.input["commits"]:
        case_id = commit["case_id"]

        if case_id not in upstream_traces:
            continue

        trace = upstream_traces[case_id]
        if trace["status"] != "ok":
            continue
        
        try:
            metadata = json.loads(trace["response"])
        except json.JSONDecodeError:
            continue
        commit["metadata"] = metadata
        commits.append(commit)
    return json.dumps({"project": case.input["project"], "commits": commits})


def attribute(record: dict, upstream_traces: dict | None) -> dict:
    """Which stage caused each failed fact of one graded release (system eval).

    Compare, for each expected commit, what stage 1 produced (upstream_traces) with the golden
    metadata (the commits in the case input carry it): if stage 1 had no usable output or got the
    relevant field wrong, the cause is stage 1; if stage 1 was right and the changelog is still
    wrong, the cause is stage 2. Returns {case_id: "stage1" | "stage2"} for the commits involved in
    a failed criterion.

    YOUR CODE (Phase 6).
    """
    raise NotImplementedError


def _words(text: str) -> int:
    return len(text.split())


def grade_case(record: dict, judge_client: LLMClient) -> dict:
    """Code-graded rubric criteria for one release (the record's golden = expected facts)."""
    if record["status"] != "ok":
        return {"case_id": record["case_id"], "outcome": "sut_error", "status": record["status"]}
    try:
        answer = json.loads(record["response"])
    except json.JSONDecodeError:
        return {"case_id": record["case_id"], "outcome": "parse_error"}
    expected = record["golden"]
    if expected is None:
        raise ValueError(f"case {record['case_id']!r} has no golden: this run can't be graded")

    entries = [(a["area"], e) for a in answer["areas"] for e in a["entries"]]
    listed = [e["case_id"] for _, e in entries]
    area_of = {e["case_id"]: area for area, e in entries}
    expected_area = {cid: area for area, cids in expected["areas"].items() for cid in cids}
    issues_of = {e["case_id"]: sorted(e["issues"]) for _, e in entries}
    breaking_listed = [b["case_id"] for b in answer["breaking_changes"]]

    return {
        "case_id": record["case_id"],
        "outcome": "graded",
        "fields": {
            # every expected commit exactly once, nothing extra
            "inclusion": sorted(listed) == sorted(expected["included"]),
            # every listed commit in its expected area (scope as is, or "other")
            "areas": all(area_of[cid] == expected_area.get(cid) for cid in listed),
            # exactly the breaking ones
            "breaking": sorted(breaking_listed) == sorted(expected["breaking"]),
            # each entry cites exactly its commit's issues
            "issues": all(issues_of[cid] == sorted(expected["issues"].get(cid, [])) for cid in listed),
            # entries ≤ 25 words, impacts ≤ 40
            "length": all(_words(e["text"]) <= ENTRY_MAX_WORDS for _, e in entries)
            and all(_words(b["impact"]) <= IMPACT_MAX_WORDS for b in answer["breaking_changes"]),
        },
    }

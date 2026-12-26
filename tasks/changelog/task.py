"""Task: changelog — the task's plugin for the harness (llm_evals).

Stage 2 of the chain: from the commits of one release and the metadata stage 1 extracted for each
(type, scope, breaking_change, issues), write release notes grouped by area, with a final section
of breaking changes. Rules: spec/rules.md.

The harness knows nothing about eval modes: it runs whatever input file it is given. Both input
files are built by build_inputs.py from datasets/releases.jsonl, and differ ONLY in where each
commit's metadata comes from:
- datasets/input_golden.jsonl   stage 1's golden labels   → output eval: is stage 2 right on its own?
- datasets/input_run_<id>.jsonl what a stage-1 run answered → system eval: is the chain right?
The golden (the facts to check) is the same in both, so a stage-1 error shows up as a failure.

Rubric, code-graded criteria (FIELDS). Judge-graded criteria about the text (effect for the user,
main change, nothing invented) are added in Phase 5, after reading real outputs.
"""

from __future__ import annotations

from pathlib import Path

from llm_client import LLMClient

TASK_DIR = Path(__file__).resolve().parent
RULES_PATH = TASK_DIR / "spec" / "rules.md"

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


def _words(text: str) -> int:
    return len(text.split())


def grade(response: dict, golden: dict, judge_client: LLMClient) -> dict[str, bool]:
    """Code-graded rubric criteria for one release. judge_client is unused until Phase 5."""
    entries = [(a["area"], e) for a in response["areas"] for e in a["entries"]]
    listed = [e["case_id"] for _, e in entries]
    area_of = {e["case_id"]: area for area, e in entries}
    golden_area = {cid: area for area, cids in golden["areas"].items() for cid in cids}
    issues_of = {e["case_id"]: sorted(e["issues"]) for _, e in entries}
    breaking_listed = [b["case_id"] for b in response["breaking_changes"]]

    return {
        # every golden commit exactly once, nothing extra
        "inclusion": sorted(listed) == sorted(golden["included"]),
        # every listed commit in its golden area (scope as is, or "other")
        "areas": all(area_of[cid] == golden_area.get(cid) for cid in listed),
        # exactly the breaking ones
        "breaking": sorted(breaking_listed) == sorted(golden["breaking"]),
        # each entry cites exactly its commit's issues
        "issues": all(issues_of[cid] == sorted(golden["issues"].get(cid, [])) for cid in listed),
        # entries ≤ 25 words, impacts ≤ 40
        "length": all(_words(e["text"]) <= ENTRY_MAX_WORDS for _, e in entries)
        and all(_words(b["impact"]) <= IMPACT_MAX_WORDS for b in response["breaking_changes"]),
    }

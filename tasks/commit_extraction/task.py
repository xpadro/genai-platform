"""Task: commit extraction — the task's plugin for the harness (llm_evals).

Extract type / scope / breaking_change / issues from a PR or commit message.
The harness is generic; everything specific to this task is here:

- RULES_PATH     the SUT's system prompt (spec/rules.md)
- OUTPUT_SCHEMA  the answer's shape, enforced by the API (structured outputs)
- FIELDS         the fields graded and reported
- grade_case()   how one frozen answer is graded

The graders read the frozen RAW response, parse it, and emit a verdict per field.
The json.loads lives here: if the raw doesn't parse, that's a GRADE (parse_error), not a crash.
LB2 boundary: code-based for the enumerable fields (type/breaking_change/issues),
LLM-judge for the open-vocabulary one (scope).
"""

from __future__ import annotations

import json
from pathlib import Path

from llm_client import LLMClient

TASK_DIR = Path(__file__).resolve().parent

# The rules live in the spec, not in code: one source for the SUT prompt and for
# whoever labels the golden set (spec/labeling.md). Editing rules.md changes the
# SUT, so its content and hash are recorded in every run's meta.
RULES_PATH = TASK_DIR / "spec" / "rules.md"

# Conventional Commits types, as in commitlint's config-conventional. Must match the
# list in rules.md (tests/test_spec.py checks it): the schema enforces the same set
# the prompt describes.
TYPES = (
    "feat", "fix", "perf", "refactor", "docs", "style",
    "test", "build", "ci", "chore", "revert",
)

# Output contract of the SUT, enforced by the API (structured outputs): the reply
# is always parseable JSON of this shape. It guarantees FORM, not content: a
# wrong scope or a made-up issue still gets through, and catching it is the eval's job.
# - scope: required but nullable -> "no scope" is an explicit null, never a missing key.
# - issues: plain strings, no pattern -> issue-key conventions vary per team/tool, and
#   a pattern would force the model to bend a "#123" into shape, hiding the error.
OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "type": {
            "type": "string",
            "enum": list(TYPES),
        },
        "scope": {"type": ["string", "null"]},
        "breaking_change": {"type": "boolean"},
        "issues": {"type": "array", "items": {"type": "string"}},
    },
    "required": ["type", "scope", "breaking_change", "issues"],
    "additionalProperties": False,
}


FIELDS = ["type", "scope", "breaking_change", "issues"]


def prepare_input(case, upstream_traces: dict | None = None) -> str:
    """The SUT gets the commit message as is (this task has no upstream stage)."""
    return case.input

# --- Code-based graders (deterministic, 0 LLM calls) ---


def grade_type(predicted: str | None, golden: str) -> bool:
    if predicted is None:
        return False

    return predicted.strip().lower() == golden.strip().lower()


def grade_breaking_change(predicted: bool | None, golden: bool) -> bool:
    return predicted == golden


def grade_issues(predicted: list[str] | None, golden: list[str]) -> bool:
    if predicted is None:
        return False

    return set(predicted) == set(golden)


# --- LLM-judge grader (for scope; open vocabulary) ---

# The judge applies the same scope criterion as spec/rules.md: same
# part with different wording matches; a broader, narrower or different part doesn't
# (the spec says a named part is used "as written", not mapped to a broader area).
# Examples are generic on purpose: never golden cases. Its hash goes into each report.
SCOPE_JUDGE_PROMPT = (
    "You grade whether two code-scope labels refer to the same part of a system.\n\n"
    "- correct: the same part, even with different wording or format "
    "(e.g. 'auth' and 'authentication'; 'order list' and 'order-list').\n"
    "- incorrect: a different part, or a broader or narrower one than the golden "
    "(e.g. 'auth' and 'billing'; 'orders' for the golden 'order history': 'orders' "
    "covers more than the order history).\n\n"
    "<predicted>{predicted}</predicted>\n"
    "<golden>{golden}</golden>\n\n"
    "First reason briefly. Then, on the final line, output exactly "
    "'VERDICT: correct' or 'VERDICT: incorrect'."
)


def grade_scope(predicted: str | None, golden: str, judge_client: LLMClient) -> bool:
    # Code short-circuits before paying for the llm judge
    if predicted == golden:  # null==null and exact-match
        return True
    if predicted is None or golden is None:
        return False  # One is null, the other is not (no equivalence)

    judge_prompt = SCOPE_JUDGE_PROMPT.format(predicted=predicted, golden=golden)

    result = judge_client.complete(
        system="", messages=[{"role": "user", "content": judge_prompt}]
    )

    if result.status != "ok":
        # Broken instrument != data: a judge that is down, truncated or refused
        # must stop the run, never be counted as an "incorrect" verdict.
        raise RuntimeError(f"judge failed (status={result.status}): {result.reason}")

    last_line = result.text.strip().splitlines()[-1]
    verdict = last_line.split("VERDICT:")[-1].strip().lower()
    return verdict == "correct"


# --- Orchestration: grade a full case ---


def grade_case(record: dict, judge_client: LLMClient) -> dict:
    # Decision 1: distinct outcomes, without blowing up.
    if record["status"] != "ok":
        return {
            "case_id": record["case_id"],
            "outcome": "sut_error",
            "status": record["status"],
        }
    try:
        response = json.loads(record["response"])
    except json.JSONDecodeError:
        return {"case_id": record["case_id"], "outcome": "parse_error"}

    golden = record["golden"]
    if golden is None:
        # No labels = nothing to grade against. Fail loud: an unlabeled run (an
        # error-analysis sample) graded by mistake must not produce a plausible report.
        raise ValueError(
            f"case {record['case_id']!r} has no golden: this run can't be graded "
            "(generate it with --generate-only and annotate it by hand)"
        )
    return {
        "case_id": record["case_id"],
        "outcome": "graded",
        "fields": {
            "type": grade_type(response.get("type"), golden["type"]),
            "breaking_change": grade_breaking_change(
                response.get("breaking_change"), golden["breaking_change"]
            ),
            "issues": grade_issues(response.get("issues"), golden["issues"]),
            "scope": grade_scope(response.get("scope"), golden["scope"], judge_client),
        },
    }

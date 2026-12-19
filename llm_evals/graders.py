"""Piece 3 of the harness: the graders.

They read the frozen RAW response, parse it, and emit a verdict per field.
The json.loads lives here: if the raw doesn't parse, that's a GRADE (parse_error), not a crash.
LB2 boundary: code-based for the enumerable fields (type/breaking_change/issues),
LLM-judge for the open-vocabulary one (scope).
"""

from __future__ import annotations

import json

from llm_client import LLMClient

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

JUDGE_MODEL = "claude-opus-4-8"  # decoupled; ideally different from/superior to the SUT

# The judge applies the same scope criterion as spec/commit_extraction/rules.md: same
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

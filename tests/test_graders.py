"""Graders with a mocked judge — no API spend.

They cover the three outcomes the harness gives a trace (graded / parse_error / sut_error,
llm_evals/grader.py) and the commit_extraction verdicts, incl. the LB2 boundary: semantic
scope ("auth" ≈ "authentication") via the judge.
"""

import json

import pytest
from llm_client import LLMResult

from llm_evals.grader import grade_trace
from tasks.commit_extraction import task
from tasks.commit_extraction.task import grade, grade_issues, grade_type

# --- Test double: a fake judge that doesn't touch the network ---


class FakeJudge:
    """Satisfies llm_client.LLMClient for grade_scope.

    grade_scope only calls .complete() and reads .status and .text from the result.
    We tell it up front which verdict it should return.
    """

    model = "fake-judge"
    fallback_model = "fake-judge-fallback"

    def __init__(self, verdict: str = "correct", status: str = "ok"):
        self._verdict = verdict
        self._status = status

    def complete(
        self, system, messages, max_tokens=1024, output_schema=None
    ) -> LLMResult:
        text = f"The reasoning goes here.\nVERDICT: {self._verdict}"
        return LLMResult(text=text, model="fake-judge", status=self._status)


# --- Helper: builds a trace like the one the runner writes ---


def make_trace(response: str, golden: dict, status: str = "ok") -> dict:
    """A trace from traces.jsonl. `response` is the SUT's RAW text."""
    return {
        "case_id": "test-case",
        "input": "irrelevant to the grader",
        "golden": golden,
        "response": response,
        "status": status,
        "model": "claude-sonnet-4-6",
        "used_fallback": False,
        "cost_usd": 0.0,
        "input_tokens": 0,
        "output_tokens": 0,
    }


GOLDEN = {
    "type": "feat",
    "scope": "auth",
    "breaking_change": False,
    "issues": ["PROJ-101"],
}


# --- Tests for the code-based graders (pure, no judge) ---


def test_grade_issues_ignores_order():
    # Decision 3: compare as sets, not as lists.
    assert grade_issues(["A", "B"], ["B", "A"]) is True



def test_grade_type_none_is_false():
    # A missing field (None) must not blow up → False.
    assert grade_type(None, "feat") is False


# --- The harness: the three outcomes of a trace ---


def test_valid_response_is_graded_with_the_task_verdicts():
    trace = make_trace(json.dumps(GOLDEN), GOLDEN)  # the SUT got everything right, valid JSON

    result = grade_trace(trace, task, FakeJudge(verdict="correct"))

    assert result == {"case_id": "test-case", "outcome": "graded", "fields": dict.fromkeys(task.FIELDS, True)}


def test_malformed_json_is_a_parse_error():
    trace = make_trace("this is not json {", GOLDEN)  # the SUT returned garbage

    assert grade_trace(trace, task, FakeJudge())["outcome"] == "parse_error"


def test_sut_down_is_a_sut_error():
    trace = make_trace(response="", golden=GOLDEN, status="unavailable")

    assert grade_trace(trace, task, FakeJudge()) == {
        "case_id": "test-case", "outcome": "sut_error", "status": "unavailable"}


# --- commit_extraction verdicts: grade(response, golden, judge) ---


def test_scope_synonym_demonstrates_LB2():
    # The SUT extracts "authentication"; the golden says "auth".
    # Exact-match (code) WOULD FAIL; the judge (mocked to correct) approves it.
    response = {**GOLDEN, "scope": "authentication"}

    fields = grade(response, GOLDEN, FakeJudge(verdict="correct"))

    assert fields["scope"] is True
    assert fields["type"] is True


def test_scope_judge_rejects():
    # golden "auth", response "billing": the judge (mocked) says incorrect → scope False
    response = {**GOLDEN, "scope": "billing"}

    assert grade(response, GOLDEN, FakeJudge(verdict="incorrect"))["scope"] is False


def test_judge_down_raises():
    response = {**GOLDEN, "scope": "authentication"}

    with pytest.raises(RuntimeError):
        grade(response, GOLDEN, FakeJudge(status="unavailable"))


def test_truncated_judge_raises_instead_of_grading_incorrect():
    """A judge reply cut at max_tokens has no VERDICT line: broken instrument, not data."""
    response = {**GOLDEN, "scope": "authentication"}

    with pytest.raises(RuntimeError, match="status=truncated"):
        grade(response, GOLDEN, FakeJudge(status="truncated"))

"""An unlabeled set (error-analysis sample) can be generated, never graded."""

import json

import pytest

from llm_evals.__main__ import run_eval
from llm_evals.dataset import load_cases
from tasks.commit_extraction import task
from tasks.commit_extraction.task import grade_case

UNLABELED = [
    {"id": "angular-abc1234", "input": "fix typo", "selection": "random"},
    {"id": "kafka-def5678", "input": "MINOR: tidy (#1)", "selection": "targeted"},
]


def _write_jsonl(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_case_without_golden_loads_with_golden_none(tmp_path):
    sample = tmp_path / "sample.jsonl"
    _write_jsonl(sample, UNLABELED)

    cases = load_cases(sample)

    assert [c.golden for c in cases] == [None, None]


def test_grading_a_trace_without_golden_fails_loud():
    record = {
        "case_id": "angular-abc1234",
        "status": "ok",
        "response": '{"type": "docs", "scope": null, "breaking_change": false, "issues": []}',
        "golden": None,
    }

    with pytest.raises(ValueError, match="no golden"):
        grade_case(record, judge_client=None)


def test_generate_only_freezes_traces_and_writes_no_report(tmp_path):
    sample = tmp_path / "sample.jsonl"
    _write_jsonl(sample, UNLABELED)
    out = tmp_path / "out"

    result = run_eval(task, sample, out, fake=True, generate_only=True)

    assert result is None
    (generations,) = (out / "runs").glob("*/traces.jsonl")
    lines = [json.loads(l) for l in generations.read_text(encoding="utf-8").splitlines()]
    assert [l["case_id"] for l in lines] == ["angular-abc1234", "kafka-def5678"]
    assert all(l["golden"] is None for l in lines)
    assert not list((out / "runs").glob("*/report.json"))


def test_full_run_on_unlabeled_set_fails_instead_of_reporting(tmp_path):
    sample = tmp_path / "sample.jsonl"
    _write_jsonl(sample, UNLABELED)
    out = tmp_path / "out"

    with pytest.raises(ValueError, match="no golden"):
        run_eval(task, sample, out, fake=True)

    assert not list((out / "runs").glob("*/report.json"))

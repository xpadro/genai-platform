"""An unlabeled set (error-analysis sample) can be generated, never graded."""

import json

import pytest

from llm_evals._offline import FakeSUT
from llm_evals.__main__ import grade_command
from llm_evals.dataset import load_cases
from llm_evals.runner import generate
from tasks.commit_extraction import task

UNLABELED = [
    {"id": "angular-abc1234", "input": "fix typo", "selection": "random"},
    {"id": "kafka-def5678", "input": "MINOR: tidy (#1)", "selection": "targeted"},
]


def _generate(tmp_path):
    sample = tmp_path / "sample.jsonl"
    sample.write_text("".join(json.dumps(r) + "\n" for r in UNLABELED), encoding="utf-8")
    run_dir = tmp_path / "run"
    generate(load_cases(sample), FakeSUT(), run_dir, task="commit_extraction", dataset=sample,
             rules_path=task.RULES_PATH, output_schema=task.OUTPUT_SCHEMA, fake=True)
    return run_dir


def test_case_without_golden_loads_with_golden_none(tmp_path):
    sample = tmp_path / "sample.jsonl"
    sample.write_text("".join(json.dumps(r) + "\n" for r in UNLABELED), encoding="utf-8")

    assert [c.golden for c in load_cases(sample)] == [None, None]


def test_an_unlabeled_set_can_be_generated(tmp_path):
    run_dir = _generate(tmp_path)

    traces = [json.loads(l) for l in (run_dir / "traces.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [t["case_id"] for t in traces] == ["angular-abc1234", "kafka-def5678"]
    assert all(t["golden"] is None for t in traces)


def test_grading_an_unlabeled_run_fails_instead_of_reporting(tmp_path):
    run_dir = _generate(tmp_path)

    with pytest.raises(ValueError, match="no golden"):
        grade_command(run_dir)

    assert not (run_dir / "report.json").exists()

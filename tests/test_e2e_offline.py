"""End-to-end offline test: dataset -> generate -> (disk) -> grade -> report.

Exercises the WIRING with the offline doubles (FakeSUT / FakeJudge), not model quality. The
fakes are deterministic, so the report numbers are exact and derivable by hand from the cases.

What unit tests can't see and this test pins:
  - N->N through DISK: N cases in -> N frozen traces -> N grades -> n_total == N.
  - The seam: grade reads only the run folder (traces.jsonl + meta.json), nothing in memory.
  - Output isolation: everything lands in the given run folder (tmp_path).

parse_error / sut_error are NOT exercised here (FakeSUT always answers valid JSON): they're
covered by test_graders.py and test_report.py.
"""

import json

import pytest

from llm_evals._offline import FakeSUT
from llm_evals.__main__ import grade_command
from llm_evals.dataset import load_cases
from llm_evals.runner import file_sha256, generate
from tasks.commit_extraction import task

# FakeSUT answers the minimal response that fits the schema, the SAME for every case:
#   {"type": "feat", "scope": "", "breaking_change": False, "issues": []}
# FakeJudge ALWAYS answers "VERDICT: correct"; grade_scope only calls it when neither
# scope is null and they differ.
CASES = [
    {
        "id": "scope-judge-right",
        "input": "feat(auth): add OAuth2 login flow",
        "golden": {
            "type": "feat",  # == feat -> True
            "scope": "auth",  # "" vs auth: judge called -> True
            "breaking_change": False,  # == False -> True
            "issues": [],  # set() == set() -> True
        },
    },
    {
        "id": "scope-judge-wrong-type",
        "input": "fix(ui): correct button alignment\n\nCloses PROJ-456",
        "golden": {
            "type": "fix",  # != feat -> False
            "scope": "ui",  # judge called -> True (a false positive by construction: it's the fake)
            "breaking_change": False,  # == False -> True
            "issues": ["PROJ-456"],  # {} != {PROJ-456} -> False
        },
    },
    {
        "id": "scope-null",
        "input": "chore!: drop Python 3.9 support\n\nBREAKING CHANGE: 3.10+. Closes PROJ-9",
        "golden": {
            "type": "chore",  # != feat -> False
            "scope": None,  # one null -> False (short-circuit, judge not called)
            "breaking_change": True,  # != False -> False
            "issues": ["PROJ-9"],  # -> False
        },
    },
]

# Computed BY HAND from the per-field comments above (3 graded cases).
EXPECTED_FIELD_ACCURACY = {
    "type": 1 / 3,
    "scope": 2 / 3,
    "breaking_change": 2 / 3,
    "issues": 1 / 3,
}


def test_offline_generate_then_grade_reports_exact_accuracy(tmp_path):
    # ARRANGE — the dataset also goes through disk, like a real run.
    dataset = tmp_path / "cases.jsonl"
    dataset.write_text("\n".join(json.dumps(case) for case in CASES), encoding="utf-8")
    run_dir = tmp_path / "run"

    # ACT — two separate steps; the only thing between them is the run folder.
    generate(load_cases(dataset), FakeSUT(), run_dir, task="commit_extraction", dataset=dataset,
             rules_path=task.RULES_PATH, output_schema=task.OUTPUT_SCHEMA, fake=True)
    report = grade_command(run_dir)

    # ASSERT 1 — exact numbers (approx for floats).
    summary = report["summary"]
    assert summary["n_total"] == len(CASES)
    assert summary["outcomes"] == {"graded": len(CASES)}
    assert summary["field_accuracy"] == pytest.approx(EXPECTED_FIELD_ACCURACY)

    # ASSERT 2 — one trace per case, in order, with the input exactly as in the dataset.
    traces = [json.loads(line) for line in (run_dir / "traces.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [t["case_id"] for t in traces] == [c["id"] for c in CASES]
    assert [t["input"] for t in traces] == [c["input"] for c in CASES]

    # ASSERT 3 — meta: which task grades it, and the dataset's identity is its CONTENT.
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    assert meta["task"] == "commit_extraction"
    assert meta["fake"] is True
    assert meta["dataset_sha256"] == file_sha256(dataset)

    # ASSERT 4 — the report on disk IS the returned report, and says who graded it.
    assert json.loads((run_dir / "report.json").read_text(encoding="utf-8")) == report
    assert set(report["grading"]) == {"judge_model", "task_graders_sha256"}


def test_structured_input_is_sent_as_json_and_frozen_as_is(tmp_path):
    dataset = tmp_path / "releases.jsonl"
    release = {"id": "r1", "input": {"project": "p", "commits": []}, "golden": None}
    dataset.write_text(json.dumps(release), encoding="utf-8")
    sent = []

    class Recorder(FakeSUT):
        def complete(self, system, messages, **kwargs):
            sent.append(messages[0]["content"])
            return super().complete(system, messages, **kwargs)

    generate(load_cases(dataset), Recorder(), tmp_path / "run", task="changelog", dataset=dataset,
             rules_path=task.RULES_PATH, output_schema=task.OUTPUT_SCHEMA)

    assert json.loads(sent[0]) == release["input"]
    trace = json.loads((tmp_path / "run" / "traces.jsonl").read_text(encoding="utf-8"))
    assert trace["input"] == release["input"]

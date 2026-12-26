import json

import pytest

from llm_evals.runner import file_sha256
from llm_evals.split import CAPABILITY, REGRESSION, assign_splits, split_runs


def _report(results: dict[str, bool]) -> dict:
    return {"cases": [
        {"case_id": cid, "outcome": "graded",
         "fields": {"type": ok, "scope": True, "breaking_change": True, "issues": True}}
        for cid, ok in results.items()
    ]}


def test_regression_only_when_fully_correct_in_every_run():
    reports = [_report({"a": True, "b": True}), _report({"a": True, "b": False}), _report({"a": True, "b": True})]

    assert assign_splits(reports) == {"a": REGRESSION, "b": CAPABILITY}


def test_ungraded_case_is_capability():
    reports = [_report({"a": True}), {"cases": [{"case_id": "a", "outcome": "sut_error"}]}]

    assert assign_splits(reports) == {"a": CAPABILITY}


def _graded_run(base, name, golden, sha, results):
    folder = base / name
    folder.mkdir()
    meta = {"dataset": golden.as_posix(), "dataset_sha256": sha}
    (folder / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(_report(results)), encoding="utf-8")
    return folder


def _golden(tmp_path):
    golden = tmp_path / "golden_v2.jsonl"
    golden.write_text('{"id": "a", "input": "x", "golden": {}}\n', encoding="utf-8")
    return golden


def test_split_file_goes_next_to_the_golden_without_touching_it(tmp_path):
    golden = _golden(tmp_path)
    before = golden.read_bytes()
    runs = [_graded_run(tmp_path, r, golden, file_sha256(golden), {"a": True}) for r in ("r1", "r2")]

    path = split_runs(runs)

    assert path == tmp_path / "golden_v2.splits.json"
    assert json.loads(path.read_text(encoding="utf-8"))["splits"] == {"a": REGRESSION}
    assert golden.read_bytes() == before


def test_runs_on_another_dataset_are_rejected(tmp_path):
    golden = _golden(tmp_path)
    runs = [_graded_run(tmp_path, r, golden, "other", {"a": True}) for r in ("r1", "r2")]

    with pytest.raises(ValueError, match="different dataset"):
        split_runs(runs)

import json

import pytest

from llm_evals.split import CAPABILITY, REGRESSION, assign_splits, split_main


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


def _fake_run(base, run_id, sha, results):
    folder = base / "runs" / run_id
    folder.mkdir(parents=True)
    (folder / "meta.json").write_text(json.dumps({"dataset_sha256": sha}), encoding="utf-8")
    (folder / "report.json").write_text(json.dumps(_report(results)), encoding="utf-8")


def test_split_file_goes_next_to_the_golden_without_touching_it(tmp_path):
    golden = tmp_path / "golden_v2.jsonl"
    golden.write_text('{"id": "a", "input": "x", "golden": {}}\n', encoding="utf-8")
    before = golden.read_bytes()
    from llm_evals.runner import dataset_sha256
    sha = dataset_sha256(golden)
    _fake_run(tmp_path, "r1", sha, {"a": True})
    _fake_run(tmp_path, "r2", sha, {"a": True})

    path = split_main(golden, ["r1", "r2"], tmp_path)

    assert path == tmp_path / "golden_v2.splits.json"
    assert json.loads(path.read_text(encoding="utf-8"))["splits"] == {"a": REGRESSION}
    assert golden.read_bytes() == before


def test_runs_on_another_dataset_are_rejected(tmp_path):
    golden = tmp_path / "golden_v2.jsonl"
    golden.write_text('{"id": "a", "input": "x", "golden": {}}\n', encoding="utf-8")
    _fake_run(tmp_path, "r1", "other", {"a": True})
    _fake_run(tmp_path, "r2", "other", {"a": True})

    with pytest.raises(ValueError, match="different dataset"):
        split_main(golden, ["r1", "r2"], tmp_path)

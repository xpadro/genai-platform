"""Changelog task: derived golden, code-graded rubric, and the input files of the two eval modes."""

import json

import pytest

from tasks.changelog import task
from tasks.changelog.build_golden import expected_facts
from tasks.changelog.build_inputs import build_cases, from_dataset, from_run


def _commit(cid, type_, scope=None, breaking=False, issues=()):
    return {"case_id": cid, "commit_text": f"{type_}: change {cid}",
            "metadata": {"type": type_, "scope": scope, "breaking_change": breaking, "issues": list(issues)}}


COMMITS = [
    _commit("c1", "fix", "router", issues=["#1"]),
    _commit("c2", "refactor", "forms", breaking=True),   # breaking refactor: appears
    _commit("c3", "test", "router"),                     # excluded
    _commit("c4", "feat", None),                          # no scope: area "other"
]
GOLDEN = expected_facts(COMMITS)


def test_expected_facts_follow_the_inclusion_and_area_rules():
    facts = GOLDEN
    assert facts["included"] == ["c1", "c2", "c4"]
    assert facts["areas"] == {"router": ["c1"], "forms": ["c2"], "other": ["c4"]}
    assert facts["breaking"] == ["c2"]
    assert facts["issues"] == {"c1": ["#1"], "c2": [], "c4": []}


GOOD = {
    "areas": [
        {"area": "router", "entries": [{"case_id": "c1", "text": "Navigation no longer fails.", "issues": ["#1"]}]},
        {"area": "forms", "entries": [{"case_id": "c2", "text": "Validators accept numbers only.", "issues": []}]},
        {"area": "other", "entries": [{"case_id": "c4", "text": "New export option.", "issues": []}]},
    ],
    "breaking_changes": [{"case_id": "c2", "impact": "Pass numbers to min and max."}],
}


def test_a_correct_changelog_passes_every_criterion():
    assert task.grade(GOOD, GOLDEN, judge_client=None) == dict.fromkeys(task.FIELDS, True)


def test_a_missing_breaking_change_fails_breaking_only():
    response = {**GOOD, "breaking_changes": []}

    fields = task.grade(response, GOLDEN, judge_client=None)

    assert fields["breaking"] is False
    assert fields["inclusion"] and fields["areas"] and fields["issues"]


def test_an_excluded_commit_listed_fails_inclusion():
    response = json.loads(json.dumps(GOOD))
    response["areas"][0]["entries"].append({"case_id": "c3", "text": "More tests.", "issues": []})

    assert task.grade(response, GOLDEN, judge_client=None)["inclusion"] is False


def test_a_long_entry_fails_length():
    response = json.loads(json.dumps(GOOD))
    response["areas"][0]["entries"][0]["text"] = "word " * 26

    assert task.grade(response, GOLDEN, judge_client=None)["length"] is False


# --- build_inputs: the same releases, metadata from one stage-1 source ---

RELEASES = [{"id": "r1", "project": "p", "commits": ["c1", "c2", "c3", "c4"], "golden": GOLDEN}]
STAGE1_DATASET = [{"id": c["case_id"], "input": c["commit_text"], "golden": c["metadata"]} for c in COMMITS]


def _trace(commit: dict, response: str, status: str = "ok") -> dict:
    return {"case_id": commit["case_id"], "input": commit["commit_text"], "golden": commit["metadata"],
            "response": response, "status": status}


def _commits(case: dict) -> dict:
    return {c["case_id"]: c for c in case["input"]["commits"]}


def test_input_from_the_golden_carries_the_golden_metadata():
    (case,), dropped = build_cases(RELEASES, from_dataset(STAGE1_DATASET))

    assert dropped == []
    assert _commits(case)["c2"] == COMMITS[1]
    assert case["golden"] == GOLDEN


def test_input_from_a_run_carries_what_stage1_answered_and_drops_failed_commits():
    traces = [
        _trace(COMMITS[0], json.dumps(COMMITS[0]["metadata"])),
        _trace(COMMITS[1], json.dumps({**COMMITS[1]["metadata"], "breaking_change": False})),  # stage-1 miss
        _trace(COMMITS[2], "not json"),                                                         # unusable
        _trace(COMMITS[3], "", status="unavailable"),                                           # failed
    ]

    (case,), dropped = build_cases(RELEASES, from_run(traces))

    assert set(_commits(case)) == {"c1", "c2"}
    assert _commits(case)["c2"]["metadata"]["breaking_change"] is False   # the stage-1 error reaches stage 2
    assert dropped == ["c3", "c4"]
    assert case["golden"] == GOLDEN                                       # the golden doesn't move
    assert "golden" not in json.dumps(case["input"])                      # no leak of the labels


def test_a_commit_missing_from_the_source_is_an_error():
    with pytest.raises(ValueError, match="wrong source"):
        build_cases(RELEASES, from_dataset(STAGE1_DATASET[:3]))

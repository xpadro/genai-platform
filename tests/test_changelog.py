"""Changelog task: derived golden, code-graded rubric, and the two eval modes."""

import json

import pytest

from llm_evals.dataset import EvalCase
from tasks.changelog import task
from tasks.changelog.build_golden import expected_facts


def _commit(cid, type_, scope=None, breaking=False, issues=()):
    return {"case_id": cid, "commit_text": f"{type_}: change {cid}",
            "metadata": {"type": type_, "scope": scope, "breaking_change": breaking, "issues": list(issues)}}


COMMITS = [
    _commit("c1", "fix", "router", issues=["#1"]),
    _commit("c2", "refactor", "forms", breaking=True),   # breaking refactor: appears
    _commit("c3", "test", "router"),                     # excluded
    _commit("c4", "feat", None),                          # no scope: area "other"
]
CASE = EvalCase(id="r1", input={"project": "p", "commits": COMMITS}, golden=expected_facts(COMMITS))


def test_expected_facts_follow_the_inclusion_and_area_rules():
    facts = CASE.golden
    assert facts["included"] == ["c1", "c2", "c4"]
    assert facts["areas"] == {"router": ["c1"], "forms": ["c2"], "other": ["c4"]}
    assert facts["breaking"] == ["c2"]
    assert facts["issues"] == {"c1": ["#1"], "c2": [], "c4": []}


def _record(answer: dict) -> dict:
    return {"case_id": "r1", "status": "ok", "response": json.dumps(answer), "golden": CASE.golden}


GOOD = {
    "areas": [
        {"area": "router", "entries": [{"case_id": "c1", "text": "Navigation no longer fails.", "issues": ["#1"]}]},
        {"area": "forms", "entries": [{"case_id": "c2", "text": "Validators accept numbers only.", "issues": []}]},
        {"area": "other", "entries": [{"case_id": "c4", "text": "New export option.", "issues": []}]},
    ],
    "breaking_changes": [{"case_id": "c2", "impact": "Pass numbers to min and max."}],
}


def test_a_correct_changelog_passes_every_criterion():
    assert task.grade_case(_record(GOOD), judge_client=None)["fields"] == dict.fromkeys(task.FIELDS, True)


def test_a_missing_breaking_change_fails_breaking_only():
    answer = {**GOOD, "breaking_changes": []}

    fields = task.grade_case(_record(answer), judge_client=None)["fields"]

    assert fields["breaking"] is False
    assert fields["inclusion"] and fields["areas"] and fields["issues"]


def test_an_excluded_commit_listed_fails_inclusion():
    answer = json.loads(json.dumps(GOOD))
    answer["areas"][0]["entries"].append({"case_id": "c3", "text": "More tests.", "issues": []})

    assert task.grade_case(_record(answer), judge_client=None)["fields"]["inclusion"] is False


def test_a_long_entry_fails_length():
    answer = json.loads(json.dumps(GOOD))
    answer["areas"][0]["entries"][0]["text"] = "word " * 26

    assert task.grade_case(_record(answer), judge_client=None)["fields"]["length"] is False


# --- prepare_input: YOUR CODE. These pin the behaviour; xfail until it's written (strict: they
#     turn red the moment it works, as a reminder to drop the marker). ---

def _sent(message: str) -> dict:
    return {c["case_id"]: c for c in json.loads(message)["commits"]}


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="prepare_input: user's piece")
def test_output_eval_sends_the_golden_metadata():
    sent = _sent(task.prepare_input(CASE, None))

    assert set(sent) == {"c1", "c2", "c3", "c4"}
    assert sent["c2"]["metadata"]["breaking_change"] is True


@pytest.mark.xfail(raises=NotImplementedError, strict=True, reason="prepare_input: user's piece")
def test_system_eval_sends_stage1_metadata_and_drops_failed_commits():
    stage1 = {
        "c1": {"status": "ok", "response": json.dumps(COMMITS[0]["metadata"]), "golden": COMMITS[0]["metadata"]},
        "c2": {"status": "ok", "response": json.dumps({**COMMITS[1]["metadata"], "breaking_change": False}),
               "golden": COMMITS[1]["metadata"]},           # stage 1 missed the breaking change
        "c3": {"status": "ok", "response": "not json", "golden": COMMITS[2]["metadata"]},  # unusable
        "c4": {"status": "unavailable", "response": "", "golden": COMMITS[3]["metadata"]},  # failed
    }

    message = task.prepare_input(CASE, stage1)
    sent = _sent(message)

    assert set(sent) == {"c1", "c2"}
    assert sent["c2"]["metadata"]["breaking_change"] is False   # the stage-1 error reaches stage 2
    assert "golden" not in message                               # no leak of the labels

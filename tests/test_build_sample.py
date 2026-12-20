import random

from tasks.commit_extraction.error_analysis.build_sample import (
    Commit,
    build_sample,
    is_merge,
    pick_random,
    to_commit,
    to_record,
)


def _commits(repo: str, n: int) -> list[Commit]:
    return [Commit(repo, f"{i:040x}", f"msg {i}", "2026-11-01T00:00:00Z") for i in range(n)]


def test_same_seed_gives_the_same_sample():
    commits = {"a/one": _commits("a/one", 50), "b/two": _commits("b/two", 50)}
    plan = {"a/one": 5, "b/two": 3}

    first = build_sample(commits, plan, seed=42)
    second = build_sample(commits, plan, seed=42)

    assert first == second
    assert len(first) == 8


def test_different_seed_gives_a_different_sample():
    commits = {"a/one": _commits("a/one", 50)}
    plan = {"a/one": 5}

    assert build_sample(commits, plan, seed=1) != build_sample(commits, plan, seed=2)


def test_small_repo_contributes_all_its_commits():
    commits = _commits("a/one", 3)

    picked = pick_random(commits, 7, random.Random(0))

    assert picked == commits


def test_merge_commits_are_detected():
    assert is_merge({"parents": [{"sha": "x"}, {"sha": "y"}]})
    assert not is_merge({"parents": [{"sha": "x"}]})


def test_record_points_to_source_and_hides_the_answer():
    raw = {
        "sha": "abcdef1234567890",
        "commit": {"message": "feat(api): x", "committer": {"date": "2026-11-01T00:00:00Z"}},
    }

    record = to_record(to_commit("angular/angular", raw), "random")

    assert record["id"] == "angular-abcdef1"  # where it comes from, not "feat-..."
    assert record["selection"] == "random"
    assert record["source"] == {
        "repo": "angular/angular",
        "sha": "abcdef1234567890",
        "committed_at": "2026-11-01T00:00:00Z",
    }
    assert "golden" not in record  # error-analysis sample, not the golden set

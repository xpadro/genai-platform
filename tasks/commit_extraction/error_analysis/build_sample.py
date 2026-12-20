"""Error analysis, step 0: build the sample of real commits whose traces we'll read.

The sample is drawn over *inputs* (commits), not traces: we only generate traces for
what we picked. One file, one line per commit, tagged with how it was selected
(`random` / `targeted`), so frequencies can later be computed over the random part only.

Reproducible in two ways:
- the sample file itself is frozen and versioned (the strong guarantee);
- regenerating it gives the same result: fixed cutoff date (fixes the population)
  + fixed seed (fixes the random pick).

This is NOT the golden set: no labels. Some of these commits will become cases later.

Usage (from the repo root):
    python -m tasks.commit_extraction.error_analysis.build_sample            # -> ./2026-12/
(the targeted commits are listed in DEFAULT_TARGETED; --targeted overrides them)
"""
from __future__ import annotations

import argparse
import json
import os
import random
from dataclasses import dataclass
from pathlib import Path

import httpx

GITHUB_API = "https://api.github.com"

# Random part of the sample: repo -> how many commits. Angular gets more (much more traffic).
DEFAULT_PLAN: dict[str, int] = {
    "angular/angular": 11,
    "apache/kafka": 7,
    "xpadro/systems": 7,
    "xpadro/testing-webapp": 7,
}
DEFAULT_CUTOFF = "2026-11-28T00:00:00Z"
DEFAULT_WINDOW = 200  # last N commits before the cutoff: the current way of writing commits
DEFAULT_SEED = 42

# Targeted part: real commits picked on purpose to cover what the random part lacks
# (2026-11-29): real breaking changes, traps that only mention "breaking", issue refs
# with a closing keyword, and features.
DEFAULT_TARGETED: list[str] = [
    "angular/angular@592a12d",  # breaking (footer), refactor
    "angular/angular@8fe025f",  # breaking (footer), feat
    "angular/angular@3b8bb72",  # trap: mentions a breaking change, isn't one
    "angular/angular@b6517a6",  # trap: "breakages"
    "angular/angular@63fa515",  # issue with closing keyword ("Fixes #")
    "angular/angular@1348dd1",  # issue with closing keyword
    "angular/angular@34ea592",  # feature
    "angular/angular@262417f",  # feature
]


@dataclass(frozen=True)
class Commit:
    repo: str
    sha: str
    message: str
    committed_at: str


# ---------- pure core (no network) ----------


def is_merge(raw: dict) -> bool:
    """A merge commit has more than one parent; it isn't a message a person wrote."""
    return len(raw.get("parents", [])) > 1


def to_commit(repo: str, raw: dict) -> Commit:
    return Commit(
        repo=repo,
        sha=raw["sha"],
        message=raw["commit"]["message"],
        committed_at=raw["commit"]["committer"]["date"],
    )


def pick_random(commits: list[Commit], k: int, rng: random.Random) -> list[Commit]:
    """k commits without replacement; all of them if there are fewer than k."""
    if k >= len(commits):
        return list(commits)
    return rng.sample(commits, k)


def to_record(commit: Commit, selection: str) -> dict:
    """One sample line. The id says where it comes from, never what the answer is."""
    short_repo = commit.repo.split("/")[1]
    return {
        "id": f"{short_repo}-{commit.sha[:7]}",
        "input": commit.message,
        "selection": selection,
        "source": {
            "repo": commit.repo,
            "sha": commit.sha,
            "committed_at": commit.committed_at,
        },
    }


def build_sample(
    commits_by_repo: dict[str, list[Commit]], plan: dict[str, int], seed: int
) -> list[dict]:
    """Random part of the sample. Repos are visited in a fixed order so the seed
    always produces the same pick."""
    rng = random.Random(seed)
    records: list[dict] = []
    for repo in sorted(plan):
        for commit in pick_random(commits_by_repo[repo], plan[repo], rng):
            records.append(to_record(commit, "random"))
    return records


# ---------- I/O edge (GitHub API, files) ----------


def fetch_commits(
    client: httpx.Client, repo: str, until: str, window: int
) -> list[Commit]:
    """Last `window` non-merge commits of the default branch before `until`."""
    commits: list[Commit] = []
    page = 1
    while len(commits) < window:
        resp = client.get(
            f"{GITHUB_API}/repos/{repo}/commits",
            params={"until": until, "per_page": 100, "page": page},
        )
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break  # history exhausted (small repos)
        commits.extend(to_commit(repo, raw) for raw in batch if not is_merge(raw))
        page += 1
    return commits[:window]


def fetch_commit(client: httpx.Client, ref: str) -> Commit:
    """One commit by reference `owner/repo@sha` (short sha is fine)."""
    repo, sha = ref.split("@")
    resp = client.get(f"{GITHUB_API}/repos/{repo}/commits/{sha}")
    resp.raise_for_status()
    return to_commit(repo, resp.json())


def github_client() -> httpx.Client:
    headers = {"Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN")  # optional: unauthenticated = 60 requests/hour
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return httpx.Client(headers=headers, timeout=httpx.Timeout(15.0, connect=5.0))


def write_sample(out_dir: Path, records: list[dict], meta: dict) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    sample_path = out_dir / "sample.jsonl"
    with sample_path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
    (out_dir / "sample.meta.json").write_text(
        json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    return sample_path


def main() -> None:
    parser = argparse.ArgumentParser(description="Sample real commits for error analysis.")
    parser.add_argument("--out", default=Path(__file__).resolve().parent / "2026-12", type=Path)
    parser.add_argument("--cutoff", default=DEFAULT_CUTOFF)
    parser.add_argument("--window", default=DEFAULT_WINDOW, type=int)
    parser.add_argument("--seed", default=DEFAULT_SEED, type=int)
    parser.add_argument("--targeted", nargs="*", default=DEFAULT_TARGETED,
                        help="owner/repo@sha references to add as selection='targeted'")
    args = parser.parse_args()

    with github_client() as client:
        commits_by_repo = {
            repo: fetch_commits(client, repo, args.cutoff, args.window)
            for repo in DEFAULT_PLAN
        }
        targeted = [fetch_commit(client, ref) for ref in args.targeted]

    records = build_sample(commits_by_repo, DEFAULT_PLAN, args.seed)
    n_random = len(records)
    random_shas = {r["source"]["sha"] for r in records}
    records += [to_record(c, "targeted") for c in targeted if c.sha not in random_shas]
    meta = {
        "cutoff": args.cutoff,
        "window": args.window,
        "seed": args.seed,
        "plan": DEFAULT_PLAN,
        "population": {repo: len(c) for repo, c in commits_by_repo.items()},
        "n_random": n_random,
        "targeted": args.targeted,
        "n_targeted": len(records) - n_random,
        "note": "Frequencies of the failure taxonomy must be computed over selection='random' only.",
    }
    path = write_sample(args.out, records, meta)
    print(f"{len(records)} commits -> {path}")


if __name__ == "__main__":
    main()

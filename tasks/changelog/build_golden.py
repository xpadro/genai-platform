"""Build the changelog golden set: releases composed ON PURPOSE from the commit-extraction golden.

Nothing is hand-labeled here. Each release lists commits of golden v2 (same repo); the expected facts
(which commits appear, their area, which are breaking, their issues) are DERIVED from the commit-
extraction labels and the inclusion rule of spec/rules.md. If a commit-extraction label changes,
re-run this script: the two goldens can't disagree.

Each case also carries every commit's text and its golden metadata: that's the output-eval input
(the ideal stage-1 output). In a system eval, prepare_input swaps that metadata for a real stage-1 run.

Usage (from the repo root):
    python -m tasks.changelog.build_golden            # -> tasks/changelog/datasets/golden_v1.jsonl
"""

from __future__ import annotations

import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parent.parent / "commit_extraction" / "datasets" / "golden_v2.jsonl"
OUT = Path(__file__).resolve().parent / "datasets" / "golden_v1.jsonl"

USER_FACING_TYPES = {"feat", "fix", "perf", "revert"}
NO_AREA = "other"

# Composed on purpose (spec/labeling.md): each release exercises at least one rule.
RELEASES: list[tuple[str, str, str, list[str]]] = [
    ("angular-r1", "angular", "breaking change whose type is refactor; excluded test and docs",
     ["angular-592a12d", "angular-e36af61", "angular-7932b39", "angular-1348dd1", "angular-5b3ea8a"]),
    ("angular-r2", "angular", "breaking feat; excluded docs and refactor",
     ["angular-8fe025f", "angular-622a7c7", "angular-34ea592", "angular-b5c8235", "angular-74b7d24"]),
    ("angular-r3", "angular", "two traps (mention breaking, aren't): no breaking change",
     ["angular-3b8bb72", "angular-b6517a6", "angular-88a931b", "angular-63fa515", "angular-262417f"]),
    ("angular-r4", "angular", "mostly excluded commits: only one entry",
     ["angular-9622da8", "angular-f82d821", "angular-295529e", "angular-8f7e15e"]),
    ("kafka-r1", "kafka", "excluded refactor and test; Jira issues",
     ["kafka-623ec1a", "kafka-a3ee9be", "kafka-a5e9e49", "kafka-39872ea"]),
    ("kafka-r2", "kafka", "docs only: empty changelog (stage-1 docs-as-fix errors would leak in)",
     ["kafka-c6b56ae", "kafka-06f5d49", "kafka-b865378"]),
    ("signal-r1", "signal", "commits without scope go to 'other'; excluded chore",
     ["Signal-Android-93a5821", "Signal-Android-5674305", "Signal-Android-80e4a18", "Signal-Android-4f91532"]),
    ("signal-r2", "signal", "inferred scopes in natural language",
     ["Signal-Android-91cbae9", "Signal-Android-327ad16", "Signal-Android-5a2e1ed", "Signal-Android-883b229"]),
    ("constructed-r1", "constructed", "two breaking (bang and sentence); excluded refactor and ci; perf and revert",
     ["constructed-01", "constructed-02", "constructed-03", "constructed-04", "constructed-05", "constructed-06"]),
]


def appears(meta: dict) -> bool:
    """Inclusion rule of spec/rules.md."""
    return meta["type"] in USER_FACING_TYPES or meta["breaking_change"]


def expected_facts(commits: list[dict]) -> dict:
    """Pure: the facts a correct changelog must satisfy, from each commit's golden metadata."""
    included = [c for c in commits if appears(c["metadata"])]
    areas: dict[str, list[str]] = {}
    for c in included:
        areas.setdefault(c["metadata"]["scope"] or NO_AREA, []).append(c["case_id"])
    return {
        "included": [c["case_id"] for c in included],
        "areas": areas,
        "breaking": [c["case_id"] for c in included if c["metadata"]["breaking_change"]],
        "issues": {c["case_id"]: c["metadata"]["issues"] for c in included},
    }


def build(source: Path = SOURCE) -> list[dict]:
    golden = {}
    for line in source.read_text(encoding="utf-8").splitlines():
        if line.strip() and not line.startswith("#"):
            row = json.loads(line)
            golden[row["id"]] = row
    cases = []
    for release_id, project, purpose, ids in RELEASES:
        commits = [{"case_id": i, "commit_text": golden[i]["input"], "metadata": golden[i]["golden"]} for i in ids]
        cases.append({
            "id": release_id,
            "input": {"project": project, "commits": commits},
            "golden": expected_facts(commits),
            "purpose": purpose,
        })
    return cases


def main() -> None:
    cases = build()
    header = ("# Changelog golden v1 — derived by tasks/changelog/build_golden.py from "
              "commit_extraction/datasets/golden_v2.jsonl. Don't edit by hand: re-run the script.\n")
    OUT.write_text(header + "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")
    print(f"{len(cases)} releases -> {OUT}")


if __name__ == "__main__":
    main()

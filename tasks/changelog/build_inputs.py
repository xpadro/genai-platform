"""Build the file the harness runs for stage 2: releases.jsonl + one stage-1 source.

releases.jsonl says which commits each release has and what its changelog must contain (golden).
This script adds, for each commit, its text and its stage-1 metadata, taken from ONE source:

    stage-1 dataset (golden_v2.jsonl)  -> metadata = the golden labels       -> input_golden.jsonl
    stage-1 run folder                 -> metadata = what stage 1 answered   -> input_run_<run>.jsonl

That is the whole difference between an output eval and a system eval: the harness runs either
file the same way. The golden is copied from releases.jsonl as is, so a stage-1 error shows up
as a stage-2 failure.

A commit whose stage-1 trace isn't usable (status != "ok", or a response that isn't JSON) is
left out of its release, and listed in the file's header: it stays in the golden, so the
`inclusion` criterion fails. A commit missing from the source altogether means the wrong source
was given: that's an error, not a stage-1 failure.

Usage (from the repo root):
    python -m tasks.changelog.build_inputs tasks/commit_extraction/datasets/golden_v2.jsonl
    python -m tasks.changelog.build_inputs tasks/commit_extraction/runs/<run_id>
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from llm_evals.runner import file_sha256, repo_path

DATASETS = Path(__file__).resolve().parent / "datasets"
RELEASES = DATASETS / "releases.jsonl"


def read_jsonl(path: Path) -> list[dict]:
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip() and not line.startswith("#")]


def from_dataset(rows: list[dict]) -> dict[str, dict]:
    """Stage-1 dataset lines -> {case_id: {"commit_text", "metadata"}}, metadata = golden."""
    return {row["id"]: {"commit_text": row["input"], "metadata": row["golden"]} for row in rows}


def from_run(traces: list[dict]) -> dict[str, dict]:
    """Stage-1 traces -> {case_id: {"commit_text", "metadata"}}, metadata = the response,
    or None if the trace isn't usable."""
    return {t["case_id"]: {"commit_text": t["input"], "metadata": usable_response(t)} for t in traces}


def usable_response(trace: dict) -> dict | None:
    if trace["status"] != "ok":
        return None
    try:
        return json.loads(trace["response"])
    except json.JSONDecodeError:
        return None


def build_cases(releases: list[dict], stage1: dict[str, dict]) -> tuple[list[dict], list[str]]:
    """Pure: releases + stage-1 outputs -> (harness cases, case_ids dropped because stage 1 failed)."""
    missing = [cid for r in releases for cid in r["commits"] if cid not in stage1]
    if missing:
        raise ValueError(f"{len(missing)} commits are not in the stage-1 source (wrong source?): {missing}")

    cases, dropped = [], []
    for release in releases:
        commits = []
        for case_id in release["commits"]:
            out = stage1[case_id]
            if out["metadata"] is None:
                dropped.append(case_id)
                continue
            commits.append({"case_id": case_id, "commit_text": out["commit_text"], "metadata": out["metadata"]})
        cases.append({
            "id": release["id"],
            "input": {"project": release["project"], "commits": commits},
            "golden": release["golden"],
        })
    return cases, dropped


def main() -> None:
    parser = argparse.ArgumentParser(prog="tasks.changelog.build_inputs")
    parser.add_argument("source", type=Path, help="stage-1 dataset (.jsonl) or stage-1 run folder")
    source = parser.parse_args().source

    if source.is_dir():
        source_file = source / "traces.jsonl"
        stage1 = from_run(read_jsonl(source_file))
        out = DATASETS / f"input_run_{source.name}.jsonl"
        metadata_is = "what stage 1 answered in this run (system eval)"
    else:
        source_file = source
        stage1 = from_dataset(read_jsonl(source_file))
        out = DATASETS / "input_golden.jsonl"
        metadata_is = "stage 1's golden labels (output eval)"

    cases, dropped = build_cases(read_jsonl(RELEASES), stage1)
    header = (
        f"# Stage-2 input built by tasks/changelog/build_inputs.py. Don't edit by hand.\n"
        f"# releases: {repo_path(RELEASES)} (sha256 {file_sha256(RELEASES)})\n"
        f"# source:   {repo_path(source_file)} (sha256 {file_sha256(source_file)})\n"
        f"# metadata: {metadata_is}\n"
        f"# dropped (unusable stage-1 output): {dropped}\n"
    )
    out.write_text(header + "".join(json.dumps(c, ensure_ascii=False) + "\n" for c in cases), encoding="utf-8")
    print(f"{len(cases)} releases, {len(dropped)} commits dropped -> {out}")


if __name__ == "__main__":
    main()

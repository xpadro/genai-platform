"""Step 1 of the harness: generate.

Sends every case of a dataset to the SUT and FREEZES what happened in a run folder:

    <run_dir>/traces.jsonl   one trace per case: what the model received, what it answered, status, cost
    <run_dir>/meta.json      the whole SUT config, so two runs can be told apart from their meta alone

It doesn't grade and doesn't parse the response: that's step 2 (grader.py), which reads these files.
Traces are written line by line, so an interrupted run keeps the calls already paid for.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from llm_client import LLMClient

from .dataset import EvalCase

REPO_ROOT = Path(__file__).resolve().parent.parent
MAX_TOKENS = 1024


def generate(
    cases: list[EvalCase],
    client: LLMClient,
    run_dir: Path,
    *,
    task: str,
    dataset: Path,
    rules_path: Path,
    output_schema: dict,
    fake: bool = False,
) -> None:
    """Send each case.input to the SUT, as is, and freeze one trace per case in run_dir."""
    system = rules_path.read_text(encoding="utf-8").strip()
    run_dir.mkdir(parents=True)  # never overwrite an existing run

    with open(run_dir / "traces.jsonl", "w", buffering=1, encoding="utf-8") as f:
        for case in cases:
            result = client.complete(
                system=system,
                messages=[{"role": "user", "content": as_text(case.input)}],
                max_tokens=MAX_TOKENS,
                output_schema=output_schema,
            )
            trace = {
                "case_id": case.id,
                "input": case.input,  # exactly what the SUT received
                "golden": case.golden,  # copied so the run keeps the labels of its day
                "response": result.text,  # raw string: parsing it is the grader's job
                "status": result.status,
                "stop_reason": result.stop_reason,
                "model": result.model,
                "used_fallback": result.used_fallback,
                "cost_usd": result.cost_usd,
                "input_tokens": result.input_tokens,
                "output_tokens": result.output_tokens,
            }
            f.write(json.dumps(trace, ensure_ascii=False) + "\n")

    meta = {
        "task": task,  # which task.py grades this run
        "fake": fake,  # a fake run is graded with the fake judge, and never committed
        "date": datetime.now().isoformat(timespec="seconds"),
        "dataset": repo_path(dataset),
        # The dataset's identity is its CONTENT: the path alone can't tell two runs apart
        # if the golden was edited in place.
        "dataset_sha256": file_sha256(dataset),
        "n_cases": len(cases),
        "model": client.model,
        "fallback_model": client.fallback_model,
        "max_tokens": MAX_TOKENS,
        "system": system,
        "rules_path": repo_path(rules_path),
        "rules_sha256": file_sha256(rules_path),
        "output_schema": output_schema,
    }
    (run_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def as_text(case_input: str | dict) -> str:
    """The model receives text: a commit message as is, a structured input as JSON."""
    if isinstance(case_input, str):
        return case_input
    return json.dumps(case_input, ensure_ascii=False)


def new_run_dir(task: str, fake: bool) -> Path:
    """tasks/<task>/runs/<timestamp>/, with a -fake suffix for fake runs (git-ignored)."""
    run_id = datetime.now().strftime("%Y-%m-%dT%H-%M-%S")
    if fake:
        run_id += "-fake"
    return REPO_ROOT / "tasks" / task / "runs" / run_id


def repo_path(path: Path) -> str:
    """Path relative to the repo root, with / separators: the same on every machine."""
    try:
        return path.resolve().relative_to(REPO_ROOT).as_posix()
    except ValueError:  # outside the repo (e.g. a test's tmp dir)
        return path.as_posix()


def file_sha256(path: Path) -> str:
    """Fingerprint of a file's CONTENT, the same on every platform.

    Line endings are normalized first: git checks files out with CRLF on Windows
    (core.autocrlf) and LF on Linux/CI, and the same commit must not give two fingerprints.
    """
    content = path.read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(content).hexdigest()

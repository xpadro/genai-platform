"""Piece 2 of the harness: the runner.

Generates and FREEZES the SUT's raw outputs (once), separating generation
from grading. Writes line by line + flush so we don't lose already-paid-for
calls if the run is interrupted. It doesn't parse: the json.loads is the grader's job.
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path

from typing import Callable

from llm_client import LLMClient

from .dataset import EvalCase

def run_dir(out_dir: str | Path, run_id: str) -> Path:
    """Everything one run produces lives together: <out>/runs/<run_id>/
    (traces.jsonl, meta.json and, once graded, report.json)."""
    return Path(out_dir) / "runs" / run_id


def load_rules(path: str | Path) -> str:
    """The SUT's system prompt: the task rules, read from the task's spec/rules.md."""
    return Path(path).read_text(encoding="utf-8").strip()


def run(
    cases: list[EvalCase],
    client: LLMClient,
    out_dir: str | Path,
    max_tokens: int = 1024,
    dataset: str | None = None,
    *,
    rules_path: str | Path,
    output_schema: dict,
    prepare_input: Callable[[EvalCase, dict | None], str],
    upstream_traces: dict[str, dict] | None = None,
    upstream_run: str | None = None,
) -> str:
    """Generate one answer per case and FREEZE them: <out>/runs/<run_id>/.

    Generic: the task provides the rules (the system prompt), the output schema and
    prepare_input(case, upstream_traces), which builds the message sent to the SUT.
    upstream_traces is None in an output eval and the traces of a real upstream run
    (by case_id) in a system eval; the run's meta traces which (upstream_run).
    """
    system = load_rules(rules_path)

    run_id = datetime.now().strftime("%Y-%m-%dT%H-%M-%S-%f")
    out = run_dir(out_dir, run_id)
    out.mkdir(parents=True, exist_ok=True)
    jsonl_path = out / "traces.jsonl"
    meta_path = out / "meta.json"

    with open(
        jsonl_path, "w", buffering=1, encoding="utf-8"
    ) as f:  # Decision 2: line-buffered
        for case in cases:
            message = prepare_input(case, upstream_traces)
            result = client.complete(
                system=system,
                messages=[{"role": "user", "content": message}],
                max_tokens=max_tokens,
                output_schema=output_schema,
            )
            trace = {
                "case_id": case.id,
                "message": message,  # exactly what the SUT received (not case.input)
                "golden": case.golden,
                "response": result.text,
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
        "run_id": run_id,
        "date": datetime.now().isoformat(),
        "dataset": dataset,  # which eval set produced this run (traceability)
        # Identity of the dataset = hash of its content. The path alone can't tell
        # two runs apart if the golden was edited in place (committed or not).
        "dataset_sha256": dataset_sha256(dataset) if dataset else None,
        "model": client.model,
        "fallback_model": client.fallback_model,
        "max_tokens": max_tokens,
        # The whole SUT config (model + prompt + params), so two runs can be
        # told apart from their meta alone.
        "system": system,
        "rules_path": str(rules_path),
        "rules_sha256": dataset_sha256(rules_path),
        "output_schema": output_schema,
        # Output eval (null) or system eval (the upstream run whose traces fed the inputs).
        "upstream_run": upstream_run,
        "n_cases": len(cases),
    }
    meta_path.write_text(
        json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return run_id


def dataset_sha256(path: str | Path) -> str:
    """Fingerprint of the dataset's CONTENT, the same on every platform.

    Line endings are normalized first: git checks the file out with CRLF on
    Windows (core.autocrlf) and LF on Linux/CI, and the same commit must not
    produce two different fingerprints.
    """
    content = Path(path).read_bytes().replace(b"\r\n", b"\n")
    return hashlib.sha256(content).hexdigest()


def load_traces(run_id: str, out_dir: str | Path) -> list[dict]:
    """Reload a frozen run from disk into traces — the inverse of `run`.

    This is the seam between generation and grading, and it goes through DISK on
    purpose: the grader consumes what was frozen, so you can re-grade a run
    (iterate the rubric) without re-generating (0 API calls). It's the mirror of
    dataset.load_cases: one line == one trace, exactly as `run` wrote it.
    """
    jsonl_path = run_dir(out_dir, run_id) / "traces.jsonl"
    traces = []

    with open(jsonl_path, "r", encoding="utf-8") as f:
        for line in f:
            traces.append(json.loads(line))

    return traces

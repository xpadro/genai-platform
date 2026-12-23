"""CLI entry point: runs an eval end to end for one task.

    python -m llm_evals run   --task commit_extraction --dataset golden_v2          # real API
    python -m llm_evals run   --task commit_extraction --dataset golden_v2 --fake   # offline smoke
    python -m llm_evals run   --task commit_extraction \\
        --set tasks/commit_extraction/error_analysis/2026-12/sample.jsonl \\
        --out tasks/commit_extraction/error_analysis/2026-12 --generate-only     # traces only
    python -m llm_evals split --task commit_extraction --dataset golden_v2 --runs <id1> <id2> <id3>

The harness is generic. Each task is a folder tasks/<task>/ whose task.py gives it
the rules (RULES_PATH), the answer's shape (OUTPUT_SCHEMA), the fields (FIELDS) and
how to grade a case (grade_case). Datasets live in tasks/<task>/datasets/, and each
run is written to tasks/<task>/runs/<run_id>/ (traces.jsonl, meta.json, report.json).

This is the ONLY place the pieces are wired together. Read run_eval() top to bottom:

    DATASET -> RUNNER -> [reload] -> GRADERS -> REPORT
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
from pathlib import Path
from types import ModuleType

from llm_client import LLMClient

from .dataset import load_cases
from .report import build_report, print_report, write_report
from .runner import load_generations, run, run_dir
from .split import split_main

JUDGE_MODEL = "claude-opus-4-8"  # decoupled; ideally different from/superior to the SUT


def load_task(name: str) -> ModuleType:
    """The task's plugin: tasks/<name>/task.py."""
    return importlib.import_module(f"tasks.{name}.task")


def task_dir(task: ModuleType) -> Path:
    return Path(task.__file__).resolve().parent


def dataset_path(task: ModuleType, dataset: str) -> Path:
    return task_dir(task) / "datasets" / f"{dataset}.jsonl"


def load_upstream_traces(task: ModuleType, run_id: str) -> dict[str, dict]:
    """Traces of a run of the task's upstream stage (task.UPSTREAM_TASK), by case_id.
    Looked up in the upstream task's runs/ and then baselines/."""
    upstream_dir = task_dir(load_task(task.UPSTREAM_TASK))
    found = [upstream_dir / "runs" / run_id / "traces.jsonl",
             *upstream_dir.glob(f"baselines/**/{run_id}/traces.jsonl")]
    path = next((p for p in found if p.is_file()), None)
    if path is None:
        raise FileNotFoundError(f"upstream run {run_id} not found under {upstream_dir}")
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    return {r["case_id"]: r for r in records}


def _load_dotenv() -> None:
    """Load .env if python-dotenv is installed (dev extra); it's optional for the package."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()  # never overrides variables already set in the environment


def _clients(fake: bool) -> tuple[LLMClient, LLMClient]:
    """Return (sut_client, judge_client): fakes offline, decoupled real clients otherwise."""
    if fake:
        from ._offline import FakeJudge, FakeSUT

        return FakeSUT(), FakeJudge()

    _load_dotenv()
    from llm_client import ProductionLLMClient

    sut = ProductionLLMClient()  # default model = the SUT under evaluation
    judge = ProductionLLMClient(model=JUDGE_MODEL)
    return sut, judge


def run_eval(
    task: ModuleType,
    cases_path: str | Path,
    out_path: str | Path | None = None,
    fake: bool = False,
    generate_only: bool = False,
    upstream_run: str | None = None,
) -> dict | None:
    """Full pipeline, or only steps 1-2 with `generate_only` (frozen traces, no
    grading): for an error-analysis sample, where there is no golden to grade
    against and the human reads the traces. Returns the report, or None."""
    out_path = Path(out_path) if out_path else task_dir(task)

    # 1. DATASET — versioned cases (input + golden), read from disk.
    cases = load_cases(cases_path)
    print(f"loaded {len(cases)} cases from {cases_path}")

    sut, judge = _clients(fake)

    # 2. RUNNER — generate once and FREEZE the raw outputs to disk; return run_id.
    # Output eval (no upstream run) or system eval (the upstream stage's real outputs).
    upstream_traces = load_upstream_traces(task, upstream_run) if upstream_run else None
    run_id = run(
        cases, sut, out_path, dataset=str(cases_path),
        rules_path=task.RULES_PATH, output_schema=task.OUTPUT_SCHEMA,
        prepare_input=task.prepare_input,
        upstream_traces=upstream_traces, upstream_run=upstream_run,
    )
    print(f"run_id = {run_id}  (frozen to {run_dir(out_path, run_id) / 'traces.jsonl'})")
    if generate_only:
        return None

    # 3. RELOAD — read the frozen run back. The runner->grader seam goes through
    #    DISK, which is what lets you re-grade without re-generating.
    records = load_generations(run_id, out_path)
    assert len(records) == len(cases), "N->N invariant broken on reload"

    # 4. GRADERS — the task grades each record; a bad SUT is a GRADE, not a crash.
    grades = [task.grade_case(rec, judge) for rec in records]

    # 5. REPORT — aggregate, persist (diffable), and print the headline.
    report = build_report(grades, task.FIELDS)
    # Who graded: the judge model and the task's grading code (task.py holds the
    # graders and the judge prompt), so a re-grade with other graders leaves a trace.
    report["grading"] = {
        "judge_model": judge.model,
        "task_graders_sha256": hashlib.sha256(Path(task.__file__).read_bytes()).hexdigest(),
    }
    path = write_report(report, run_id, out_path)
    print_report(report)
    print(f"report written to {path}")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(prog="llm_evals")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run an eval end to end for one task")
    p_run.add_argument("--task", required=True, help="task folder name under tasks/")
    which = p_run.add_mutually_exclusive_group(required=True)
    which.add_argument("--dataset", help="dataset name in tasks/<task>/datasets/ (e.g. golden_v2)")
    which.add_argument("--set", dest="set_path", type=Path, help="explicit path to a JSONL set")
    p_run.add_argument("--fake", action="store_true", help="offline smoke test (no API spend)")
    p_run.add_argument("--generate-only", action="store_true",
                       help="only generate and freeze the traces (no grading): for error-analysis samples")
    p_run.add_argument("--out", dest="out_path", type=Path,
                       help="base dir for runs/<run_id>/ (default: tasks/<task>/)")
    p_run.add_argument("--upstream-run", help="system eval: run_id of the upstream stage whose "
                       "outputs feed this task (omit for an output eval)")

    p_split = sub.add_parser("split", help="regression/capability from k graded runs of one dataset")
    p_split.add_argument("--task", required=True)
    p_split.add_argument("--dataset", required=True)
    p_split.add_argument("--runs", nargs="+", required=True, help="run_ids (k >= 2)")
    p_split.add_argument("--out", dest="out_path", type=Path,
                         help="base dir where runs/<run_id>/ live (default: tasks/<task>/)")

    args = parser.parse_args()
    task = load_task(args.task)
    if args.command == "split":
        split_main(dataset_path(task, args.dataset), args.runs, args.out_path or task_dir(task))
    elif args.command == "run":
        cases_path = args.set_path or dataset_path(task, args.dataset)
        run_eval(task, cases_path, args.out_path, fake=args.fake,
                 generate_only=args.generate_only, upstream_run=args.upstream_run)


if __name__ == "__main__":
    main()

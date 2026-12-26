"""CLI of the eval harness. Three commands; each one reads files and writes files.

    python -m llm_evals generate <task> <dataset.jsonl> [--fake]
        -> tasks/<task>/runs/<run_id>/traces.jsonl + meta.json

    python -m llm_evals grade <run_dir>
        -> <run_dir>/report.json

    python -m llm_evals split <run_dir> <run_dir> [...]
        -> <dataset>.splits.json, next to the dataset the runs were made on

A task is a folder tasks/<task>/ whose task.py gives the harness four things:
RULES_PATH (the SUT's system prompt), OUTPUT_SCHEMA (the response's shape), FIELDS (the
graded fields) and grade(response, golden, judge) -> {field: bool}.

generate and grade are separate on purpose: the run is frozen on disk in between, so it
can be read, re-graded or fed to the next stage without paying for it again.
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
from .grader import grade_traces, load_traces
from .report import build_report, print_report, write_report
from .runner import generate, new_run_dir
from .split import split_runs

JUDGE_MODEL = "claude-opus-4-8"  # decoupled from the SUT; ideally stronger


def load_task(name: str) -> ModuleType:
    """The task's plugin: tasks/<name>/task.py."""
    return importlib.import_module(f"tasks.{name}.task")


def generate_command(task_name: str, dataset: Path, fake: bool) -> Path:
    task = load_task(task_name)
    cases = load_cases(dataset)
    run_dir = new_run_dir(task_name, fake)
    print(f"{len(cases)} cases from {dataset}")

    generate(
        cases, sut_client(fake), run_dir,
        task=task_name, dataset=dataset, rules_path=task.RULES_PATH,
        output_schema=task.OUTPUT_SCHEMA, fake=fake,
    )
    print(f"frozen -> {run_dir}")
    print(f"next:     python -m llm_evals grade {run_dir}")
    return run_dir


def grade_command(run_dir: Path) -> dict:
    meta = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))
    task = load_task(meta["task"])
    judge = judge_client(meta["fake"])

    grades = grade_traces(load_traces(run_dir), task, judge)
    report = build_report(grades, task.FIELDS)
    # Who graded: a re-grade with another judge or other graders leaves a trace.
    report["grading"] = {
        "judge_model": judge.model,
        "task_graders_sha256": hashlib.sha256(Path(task.__file__).read_bytes()).hexdigest(),
    }
    path = write_report(report, run_dir)
    print_report(report)
    print(f"report -> {path}")
    return report


def sut_client(fake: bool) -> LLMClient:
    if fake:
        from ._offline import FakeSUT

        return FakeSUT()
    from llm_client import ProductionLLMClient

    _load_dotenv()
    return ProductionLLMClient()  # default model = the SUT under evaluation


def judge_client(fake: bool) -> LLMClient:
    if fake:
        from ._offline import FakeJudge

        return FakeJudge()
    from llm_client import ProductionLLMClient

    _load_dotenv()
    return ProductionLLMClient(model=JUDGE_MODEL)


def _load_dotenv() -> None:
    """Load .env if python-dotenv is installed (dev extra); never overrides the environment."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()


def main() -> None:
    parser = argparse.ArgumentParser(prog="llm_evals")
    sub = parser.add_subparsers(dest="command", required=True)

    p_gen = sub.add_parser("generate", help="send a dataset to the SUT and freeze the run")
    p_gen.add_argument("task", help="task folder under tasks/ (e.g. commit_extraction)")
    p_gen.add_argument("dataset", type=Path, help="path to the dataset .jsonl")
    p_gen.add_argument("--fake", action="store_true", help="offline doubles, no API spend (run is git-ignored)")

    p_grade = sub.add_parser("grade", help="grade a frozen run and write its report.json")
    p_grade.add_argument("run_dir", type=Path)

    p_split = sub.add_parser("split", help="regression/capability from k graded runs of one dataset")
    p_split.add_argument("run_dirs", type=Path, nargs="+")

    args = parser.parse_args()
    if args.command == "generate":
        generate_command(args.task, args.dataset, args.fake)
    elif args.command == "grade":
        grade_command(args.run_dir)
    elif args.command == "split":
        split_runs(args.run_dirs)


if __name__ == "__main__":
    main()

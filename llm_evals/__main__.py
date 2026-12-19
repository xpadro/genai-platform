"""CLI entry point: orchestrates the four pieces end-to-end.

    GOLDEN=data/datasets/commit_extraction/golden_v2.jsonl
    python -m llm_evals run --set $GOLDEN                    # real API
    python -m llm_evals run --set $GOLDEN --fake             # offline smoke
    python -m llm_evals run --set $GOLDEN --out /tmp/evals   # custom output base dir
    python -m llm_evals run --set data/error_analysis/commit_extraction-2026-12/sample.jsonl \
        --out data/error_analysis/commit_extraction-2026-12 --generate-only   # traces only, no grading
    python -m llm_evals split --set $GOLDEN --runs <run_id> <run_id> <run_id>  # regression/capability

This is the ONLY place the four pieces are wired together. Read run_eval() top
to bottom to see the whole pipeline:

    DATASET -> RUNNER -> [reload] -> GRADERS -> REPORT

Outputs go under a single base dir (`--out`, default `data`): one folder per run,
<out>/runs/<run_id>/ with traces.jsonl, meta.json and report.json. Relative paths
resolve against the current working directory, so run it from the repo root.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from llm_client import LLMClient

from .dataset import load_cases
import hashlib

from .graders import JUDGE_MODEL, SCOPE_JUDGE_PROMPT, grade_case
from .report import build_report, print_report, write_report
from .runner import load_generations, run, run_dir
from .split import split_main


def _load_dotenv() -> None:
    """Load .env if python-dotenv is installed (dev extra); it's optional for the package."""
    try:
        from dotenv import load_dotenv
    except ImportError:
        return
    load_dotenv()  # never overrides variables already set in the environment


def _clients(fake: bool) -> tuple[LLMClient, LLMClient]:
    """Return (sut_client, judge_client).

    Fake doubles offline; decoupled real clients otherwise (the judge is a
    different/superior model to the SUT — see graders.JUDGE_MODEL).
    """
    if fake:
        from ._offline import FakeJudge, FakeSUT

        return FakeSUT(), FakeJudge()

    _load_dotenv()
    from llm_client import ProductionLLMClient

    sut = ProductionLLMClient()  # default model = the SUT under evaluation
    judge = ProductionLLMClient(model=JUDGE_MODEL)
    return sut, judge


def run_eval(
    cases_path: str | Path,
    out_path: str | Path,
    fake: bool = False,
    generate_only: bool = False,
) -> dict | None:
    """Full pipeline, or only steps 1-2 with `generate_only` (frozen traces, no
    grading): for an error-analysis sample, where there is no golden to grade
    against and the human reads the traces. Returns the report, or None."""
    out_path = Path(out_path)

    # 1. DATASET — versioned cases (input + golden), read from disk.
    cases = load_cases(cases_path)
    print(f"loaded {len(cases)} cases from {cases_path}")

    sut, judge = _clients(fake)

    # 2. RUNNER — generate once and FREEZE the raw outputs to disk; return run_id.
    run_id = run(cases, sut, out_path, dataset=str(cases_path))
    print(
        f"run_id = {run_id}  (frozen to {run_dir(out_path, run_id) / 'traces.jsonl'})"
    )
    if generate_only:
        return None

    # 3. RELOAD — read the frozen run back into records. The runner->grader seam
    #    goes through DISK, which is what lets you re-grade without re-generating.
    #    (load_generations is YOUR CODE in runner.py.)
    records = load_generations(run_id, out_path)
    assert len(records) == len(cases), "N->N invariant broken on reload"

    # 4. GRADERS — score each record (code-based + judge); a bad SUT is a GRADE,
    #    not a crash (parse_error / sut_error).
    grades = [grade_case(rec, judge) for rec in records]

    # 5. REPORT — aggregate, persist (diffable), and print the headline.
    report = build_report(grades)
    # Who graded: re-grading with another judge must leave a trace in the report
    # (the run's meta.json describes the SUT, not the graders).
    report["grading"] = {
        "judge_model": judge.model,
        "scope_judge_prompt_sha256": hashlib.sha256(SCOPE_JUDGE_PROMPT.encode()).hexdigest(),
    }
    path = write_report(report, run_id, out_path)
    print_report(report)
    print(f"report written to {path}")

    return report


def main() -> None:
    parser = argparse.ArgumentParser(prog="llm_evals")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run the eval pipeline end-to-end")
    p_run.add_argument(
        "--set", dest="set_path", required=True, help="path to the eval set JSONL"
    )
    p_run.add_argument(
        "--fake", action="store_true", help="offline smoke test (no API spend)"
    )

    p_run.add_argument(
        "--generate-only",
        action="store_true",
        help="only generate and freeze the traces (no grading): for error-analysis samples",
    )
    p_run.add_argument(
        "--out",
        dest="out_path",
        required=False,
        default=Path("data"),
        help="output directory",
        type=Path,
    )

    p_split = sub.add_parser(
        "split", help="assign regression/capability from k graded runs of the same dataset"
    )
    p_split.add_argument("--set", dest="set_path", required=True, help="golden set JSONL")
    p_split.add_argument("--runs", nargs="+", required=True, help="run_ids (k >= 2)")
    p_split.add_argument("--out", dest="out_path", default=Path("data"), type=Path,
                         help="base dir where runs/<run_id>/ live")

    args = parser.parse_args()
    if args.command == "split":
        split_main(args.set_path, args.runs, args.out_path)
    elif args.command == "run":
        run_eval(
            args.set_path, args.out_path, fake=args.fake, generate_only=args.generate_only
        )


if __name__ == "__main__":
    main()

"""Split the golden set into regression / capability from k graded runs.

- regression: cases the current SUT gets fully right (every field) in ALL k runs.
  A later failure here is an alarm: something that worked broke.
- capability: everything else, including cases right only some of the time
  (2 of 3 isn't reliable). The hill to climb.

The split lives in its OWN file next to the golden (<golden>.splits.json), not
inside it: moving a case between splits must not change the dataset's content,
and therefore its dataset_sha256 (the identity that says whether runs compare).
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from .runner import dataset_sha256, run_dir

REGRESSION = "regression"
CAPABILITY = "capability"


def case_passes(grade: dict) -> bool:
    """A case passes a run only if it was graded and every field is correct."""
    return grade["outcome"] == "graded" and all(grade["fields"].values())


def assign_splits(reports: list[dict]) -> dict[str, str]:
    """Pure: k reports of the same dataset -> {case_id: regression|capability}."""
    passes: dict[str, list[bool]] = {}
    for report in reports:
        for grade in report["cases"]:
            passes.setdefault(grade["case_id"], []).append(case_passes(grade))
    k = len(reports)
    return {
        case_id: REGRESSION if len(results) == k and all(results) else CAPABILITY
        for case_id, results in passes.items()
    }


def splits_path(golden: str | Path) -> Path:
    golden = Path(golden)
    return golden.with_name(f"{golden.stem}.splits.json")


def split_main(golden: str | Path, run_ids: list[str], out_dir: str | Path = "data") -> Path:
    if len(run_ids) < 2:
        raise ValueError("need at least 2 runs: one sample can't tell signal from noise")
    expected = dataset_sha256(golden)
    reports = []
    for run_id in run_ids:
        folder = run_dir(out_dir, run_id)
        meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
        if meta.get("dataset_sha256") != expected:
            raise ValueError(f"run {run_id} was made on a different dataset than {golden}")
        reports.append(json.loads((folder / "report.json").read_text(encoding="utf-8")))

    splits = assign_splits(reports)
    path = splits_path(golden)
    payload = {
        "dataset": str(golden),
        "dataset_sha256": expected,
        "runs": run_ids,
        "k": len(run_ids),
        "date": date.today().isoformat(),
        "rule": "regression = every field correct in all k runs; capability = the rest",
        "splits": dict(sorted(splits.items())),
    }
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    n_reg = sum(1 for s in splits.values() if s == REGRESSION)
    print(f"{n_reg} regression / {len(splits) - n_reg} capability -> {path}")
    return path

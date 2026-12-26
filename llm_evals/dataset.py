"""The dataset: cases versioned in JSONL (git), one per line.

Each line has an `id`, an `input` (what the SUT receives, as is) and a `golden` (the right
answer for this task). Other keys (tags, provenance, purpose...) are for humans and are
dropped here. Lines starting with # are comments.

`golden` is optional: an error-analysis sample (real commits, not labeled yet) has none.
Such a set can be GENERATED but never GRADED (grader.grade_traces raises).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class EvalCase:
    id: str
    input: str | dict  # text (commit extraction) or structured (changelog: a release)
    golden: dict | None


def load_cases(path: Path) -> list[EvalCase]:
    cases: list[EvalCase] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        row = json.loads(line)
        cases.append(EvalCase(id=row["id"], input=row["input"], golden=row.get("golden")))
    return cases

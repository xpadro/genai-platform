# Error analysis — commit extraction (2026-12)

[← genai-platform](../../../README.md)

Before building golden set v2, we ran the model on **real commits with no labels**, read every
output and grouped the failures. The goal was not to score the model but to find **what to
measure**: the result fed the spec (`spec/commit_extraction/rules.md`) and the golden set.

| File | What it is |
|---|---|
| `sample.jsonl` (+ `sample.meta.json`) | 40 real commits (32 random, stratified by repo; 8 targeted). Regenerates identically: cutoff date + seed (`llm_evals/sample_commits.py`) |
| `runs/<run_id>/` | Frozen traces of the sample, generated without grading (`run --generate-only`) |
| `notes.jsonl` | Open coding: one note per trace (first failure seen), linked by `run_id` + `case_id`; traces are never edited |
| `taxonomy.md` | Axial coding: failures grouped and counted (frequencies over the random part only), plus the spec gaps found |

Main finding: almost every failure was a **gap in the spec**, not a model error.

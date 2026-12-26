# Error analysis

[← task](../README.md)

**What it is:** before building a golden set, run the model on **real inputs with no labels**, read
every answer and group the failures. It doesn't score the model: it finds **what to measure**. Its
output feeds the spec (`spec/rules.md`) and the golden set (`datasets/`).

**The process, and where each step lives:**

| Step | What | How |
|---|---|---|
| 0. Sample | Pick real commits to read: mostly random, some targeted | `build_sample.py` → `<study>/sample.jsonl` (cutoff date + seed: regenerates identically) |
| 1. Traces | Run the SUT on the sample, **without grading** (there are no labels) | `python -m llm_evals generate commit_extraction <study>/sample.jsonl`, then move the run folder to `<study>/runs/` (`grade` refuses an unlabeled run) |
| 2. Open coding | One free-text note per trace: the first failure seen | `<study>/notes.jsonl` (linked by `run_id` + `case_id`; traces are never edited) |
| 3. Axial coding | Group the notes into categories and count them (random part only) | `<study>/taxonomy.md` |

`build_sample.py` usage (from the repo root): `python -m tasks.commit_extraction.error_analysis.build_sample`.

**Studies:** [`2026-12/`](2026-12/README.md) — 40 real commits; main finding: almost every failure
was a gap in the spec, not a model error.

# Baselines

[← task](../README.md)

Named copies of the runs worth keeping. Every run in `runs/` is versioned too (except `-fake`
ones); a baseline gives a run a **name** (`run-4-golden-v2-fixed`) and a row in the baseline table, so
a figure in the README can point to it.

## Why keep runs if the golden set is already in git?

The golden set (inputs and labels) doesn't say **what the model answered**, and that can't be
regenerated:

- the model is not deterministic: the same golden and prompt tomorrow give slightly different answers;
- models get retired: an old run may become impossible to reproduce;
- re-running costs money and time.

## What each file is for

Every baseline is a copy of one `runs/<run_id>/` folder:

| File | What it is | What it's for |
|---|---|---|
| `report.json` | Accuracy per field and the grade of every case | Compare with later runs ("type was 87.5%, now 92.5%") |
| `traces.jsonl` | One trace per case: `input` (what the model received), raw `response`, status, cost, **and a copy of that day's label** | Re-grade with a new grader without re-generating (0 API calls). It grades against the **old labels**, so only the grader changes |
| `meta.json` | `task` (which `task.py` grades it), the full SUT config: model, params, schema, **the full prompt text**, `dataset_sha256`, `rules_sha256` | Tell what changed between two runs; tell whether two runs are comparable (same `dataset_sha256` = same golden) without needing the old golden; even re-run the old SUT, since the prompt is stored in full |

If you ever need the exact golden of an old run, its `dataset_sha256` lets you find it in git.

**Who graded it:** since 2026-12-19, `report.json` records the judge (`grading.judge_model` +
`task_graders_sha256`, the hash of the task's `task.py`, i.e. the graders' code). Baselines 0–3
predate this and don't.

Re-grade any baseline (new grader, same frozen answers): `python -m llm_evals grade <its folder>`.

**Migrated on 2026-12-26** (harness redesign, keys only, no value changed): the trace field
`message` is `input` again, and each `meta.json` gained `task` and `fake: false`, lost
`upstream_run`, and stores `dataset`/`rules_path` relative to the repo root (they were absolute
Windows paths). Paths of runs 0–3 point to the layout of their day (`data/...`).

## When a run becomes a baseline

Name a run **only when a number or a decision will depend on its outputs later**. The test: *would someone need these answers to justify a figure in the README or
to compare against?*

| Keep it | Example |
|---|---|
| **A new reference point (re-baseline)**: the golden, the spec or the model changed and the series is cut | `run-3-golden-v2`, `run-4-golden-v2-fixed` |
| **The before and after of a change you adopt** (prompt, schema, model): the after becomes the new reference | `run-0` (fences) → `run-1` (structured outputs) |
| **A run that taught something** you documented (a failure mode, a labeling error) | `run-0`: why the SUT got structured outputs |
| **The k runs behind a split**: the split must be traceable to its runs | the 3 runs of a re-baseline |

| Don't keep it | Why |
|---|---|
| Offline / `--fake` runs, smoke tests | They measure the wiring, not the model (and are never committed) |
| Runs that failed or were interrupted | Incomplete: they'd bias any comparison |
| Exploratory runs of a change you didn't adopt | Nothing depends on them (note the finding, drop the run) |
| Error-analysis runs | They already live, versioned, in their study (`error_analysis/<study>/runs/`) |

## Rules

- **Never overwrite a baseline.** A run is an immutable snapshot. A new baseline goes in a new folder.
- **Name = order + what changed** (`run-4-golden-v2-fixed`), and add a row to the baseline table in
  [`llm_evals/README.md`](../../../llm_evals/README.md#baseline-real-runs-2026-11-18) saying what it taught.
- A baseline is comparable only with runs on the same golden (`dataset_sha256`). When the golden
  changes, the series is cut and a new baseline (re-baseline) is the new starting point.

| Folder | Golden | Note |
|---|---|---|
| `run-0-no-format/` | v1 | Fences around the JSON → 8/8 `parse_error` |
| `run-1-structured/` | v1 | Structured outputs: everything graded |
| `run-2-scope-rule/` | v1 | `scope` rule + 2 golden cases fixed |
| `run-3-golden-v2/` | v2 (first labels) | Re-baseline k=3 (3 runs). Found 2 labeling errors; kept as history |
| `run-4-golden-v2-fixed/` | v2 (2 labels fixed) | **Current reference.** Re-baseline k=3 with the same SUT as run-3 and the explicit granularity criterion in the scope judge. Results and open points: [`llm_evals/README.md`](../../../llm_evals/README.md#golden-v2-labels-fixed-2026-12-23) |

# Baselines

[← genai-platform](../../README.md)

Copies of the eval runs worth keeping. `data/runs/` is git-ignored; this folder is the **only place
where what the model answered is versioned**.

## Why keep them if the golden set is already in git?

Git keeps the **golden set** (inputs and labels). It does not keep **what the model answered**, and
that can't be regenerated:

- the model is not deterministic: the same golden and prompt tomorrow give slightly different answers;
- models get retired: an old run may become impossible to reproduce;
- re-running costs money and time.

## What each file is for

Every baseline is a copy of one `data/runs/<run_id>/` folder:

| File | What it is | What it's for |
|---|---|---|
| `report.json` | Accuracy per field and the grade of every case | Compare with later runs ("type was 87.5%, now 92.5%") |
| `traces.jsonl` | One line per case: input, raw model answer, status, cost, **and a copy of that day's label** | Re-grade with a new grader without re-generating (0 API calls). It grades against the **old labels**, so only the grader changes |
| `meta.json` | The full SUT config: model, params, schema, **the full prompt text**, `dataset_sha256`, `rules_sha256` | Tell what changed between two runs; tell whether two runs are comparable (same `dataset_sha256` = same golden) without needing the old golden; even re-run the old SUT, since the prompt is stored in full |

If you ever need the exact golden of an old run, its `dataset_sha256` lets you find it in git.

**Who graded it:** since 2026-12-19, `report.json` records the judge (`grading.judge_model` +
`scope_judge_prompt_sha256`). Baselines 0–3 predate this and don't. The graders' code version is still
not recorded.

## Rules

- **Never overwrite a baseline.** A run is an immutable snapshot. A new baseline goes in a new folder.
- **Name = order + what changed** (`run-4-golden-v2-fixed`), and add a row to the baseline table in
  [`llm_evals/README.md`](../../llm_evals/README.md#baseline-real-runs-2026-11-18) saying what it taught.
- A baseline is comparable only with runs on the same golden (`dataset_sha256`). When the golden
  changes, the series is cut and a new baseline (re-baseline) is the new starting point.

| Folder | Golden | Note |
|---|---|---|
| `run-0-no-format/` | v1 | Fences around the JSON → 8/8 `parse_error` |
| `run-1-structured/` | v1 | Structured outputs: everything graded |
| `run-2-scope-rule/` | v1 | `scope` rule + 2 golden cases fixed |
| `run-3-golden-v2/` | v2 (first labels) | Re-baseline k=3 (3 runs). Found 2 labeling errors; kept as history |

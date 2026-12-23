# llm_evals — reproducible eval harness

[← genai-platform](../README.md) · related: [spec](../tasks/commit_extraction/spec/README.md) · [baselines](../tasks/commit_extraction/baselines/README.md) · [error analysis](../tasks/commit_extraction/error_analysis/README.md)

Measures, in a **reproducible and diffable** way, whether the SUT (the LLM client from `llm_client`)
correctly extracts structured-output metadata from PR/commit text.

## Terms

| Term | What it is | Here |
|---|---|---|
| **Eval** | A way to measure one behaviour of an LLM system: **cases + the rule that decides if an answer is right** | "Extract type/scope/breaking/issues from a commit": golden v2 + graders |
| **Eval suite** | All the evals of a system | One eval today; the changelog stage will add a second |
| **Eval harness** | **The machinery that runs evals end to end**: load cases, call the SUT, freeze answers, grade, report | This module: runner, graders, report, CLI, split |
| **SUT** (system under test) | What is being evaluated | Model + prompt (`tasks/<task>/spec/rules.md`) + parameters |

This is a **system (application) eval**: it measures whether *this* system does *this* task well,
not what the model knows in general (that's a model benchmark, e.g. MMLU). Calling the model is part
of the eval: to measure a behaviour you have to trigger it.

## How an eval works (in one minute)

1. **Spec** — the task rules, written once: [`spec/`](../tasks/commit_extraction/spec/README.md). The model gets `rules.md`
   as its prompt; labelers follow `rules.md` + `labeling.md`.
2. **Golden set** — the cases with the right answer, labeled by applying the spec:
   [`datasets/`](../tasks/commit_extraction/datasets/).
3. **Run** — the runner sends each case to the SUT and **freezes** the raw answers in
   `tasks/<task>/runs/<run_id>/`. Generation and grading are separate steps.
4. **Grade + report** — the task's graders score each frozen answer (code for the closed fields, an
   LLM judge for `scope`); the report, with accuracy per field and per case, goes to
   `tasks/<task>/runs/<run_id>/report.json`.
5. **Keep what matters** — runs are scratch (git-ignored). A run is copied to
   [`tasks/<task>/baselines/`](../tasks/commit_extraction/baselines/README.md) only when a number or a
   decision depends on it: a new reference point (re-baseline), the before/after of a change you adopt,
   or the k runs behind a split. `split` labels each case **regression** (always right) or
   **capability** (still failing) → `tasks/<task>/datasets/<golden>.splits.json`.

Before building the golden set we read real model outputs and grouped the failures:
[error analysis](../tasks/commit_extraction/error_analysis/README.md).

## What "reproducible" means here

The model is **not deterministic**: the same case can get a different answer on every call. So
reproducible does **not** mean "same output every time" (impossible). It means **the same
measurement process**: anyone can repeat a run under exactly the same conditions, and when two runs
differ you can tell why. Five things make that true:

| # | What | How | Why it matters |
|---|---|---|---|
| 1 | **The whole SUT config is recorded** | Each run's `meta.json` stores model, params, schema and the **full prompt** (the spec's `rules.md` content + `rules_sha256`) | You can repeat the run, or explain a difference between two runs, from their `meta.json` alone |
| 2 | **The dataset is identified by its content** | `dataset_sha256` = hash of the golden file (line endings normalized) | Same hash = same golden = runs are comparable. A path or a git commit can't tell (the file may be edited in place, or the run made with uncommitted changes) |
| 3 | **Answers are frozen before grading** | The runner writes the raw answers to `traces.jsonl`; graders read them later | Re-grading the same answers removes the **SUT's** sampling noise. Code-graded fields (`type`, `breaking_change`, `issues`) re-grade identically; the judge-graded field (`scope`) can still move a little, because **the judge also samples** (see below) |
| 4 | **Aggregation is deterministic** | `report.py` is a pure function: same grades → same numbers | If two reports differ, the cause is the model or the judge, never the counting |
| 5 | **Every artifact is on disk, as JSON** | `runs/<run_id>/`: traces, meta, report | **Diffable**: compare two runs file by file and see exactly which cases changed, not just that a number moved |

What it does **not** remove, and how it's handled:

- **The model's own variance.** One answer per case can't tell signal from noise → run **k times**
  (the split uses k = 3) and look at consistency, not one number.
- **The judge is also non-deterministic**, so re-grading the same answers can move `scope` slightly.
  To tell a real grader change from judge noise: compare the code-graded fields (exact), re-run the
  judge more than once on the same answers, and validate the judge against human labels (C-D3).
- **Who graded:** `meta.json` describes the SUT; since 2026-12-19 each `report.json` also records the judge (`grading.judge_model` + `scope_judge_prompt_sha256`). Still not recorded: the graders' code version, and reports older than that date.

Guiding principle: **separate generation from grading**. The runner generates and *freezes* the raw
outputs once (expensive, non-deterministic); the grader scores them afterwards (cheap, deterministic,
re-runnable at 0 API cost). Freezing the raw output is what makes *error analysis* honest: the failure
you analyze doesn't disappear when you re-generate.

## Flow

```text
                         tasks/<task>/datasets/golden_vN.jsonl ← INPUT, versioned
                         {id, input, golden}            (one line per case)
                                 │
                                 │ dataset.load_cases()
                                 ▼
                           list[EvalCase]
                                 │
                                 │ runner: for each case → client.complete(input)
                                 ▼
                            LLMResult                   (.text = RAW text, unparsed
                          (text, status, model,          + status/model/cost/tokens)
                           cost_usd, tokens, …)
                                 │
                                 │ runner writes TWO files per run:
                                 ▼
   ┌─────────────────────────────────────────────────────────────────────────────┐
   │ OUTPUT of 1 run = tasks/<task>/runs/<run_id>/  (one folder per run)            │
   │                                                                               │
   │  traces.jsonl                ← 1 LINE PER CASE (N cases → N lines)            │
   │    {case_id, input, golden, response(raw), status, stop_reason,               │
   │     model, used_fallback, cost_usd, tokens}                                   │
   │                                                                               │
   │  meta.json                   ← ONCE per run (what's common to the run)        │
   │    {run_id, date, dataset, dataset_sha256, model, fallback_model,             │
   │     max_tokens, system, output_schema, n_cases}                               │
   └─────────────────────────────────────────────────────────────────────────────┘
                                 │
                                 │ grader reads the frozen JSONL:
                                 │   parsed = json.loads(response)   ← parsing lives HERE, not in the runner
                                 │   code-based: type / breaking_change / issues
                                 │   llm-judge:  scope  ("auth" ≈ "authentication")
                                 ▼
                            list[Grade]  (per case, per field)
                                 │
                                 │ report: aggregates (accuracy / P·R·F1) + per-case table
                                 ▼
                    report to disk (JSON/CSV), diffable across runs
```

## How the pieces relate

- **`case_id` is the key that ties everything together.** It's born in the golden set (`id`), travels to the
  generation record (`case_id`), and is how the grader joins output ↔ golden and the report joins grade ↔ case.
  Without it there's no join and no re-grading.
- **The `golden` is *copied* into `traces.jsonl`** (not referenced). This makes the traces file
  **self-contained**: the grader scores without reopening the dataset, and the run is snapshotted exactly as the
  golden was that day (if tomorrow you edit the golden set, old runs don't change).
- **`response` is frozen RAW.** The `json.loads()` is the *grader's* responsibility, not the runner's.
  Reason: if the model emits malformed JSON, `json.loads` blows up → if the runner parsed, you'd lose the
  raw output and be blind to exactly that failure mode. With the raw output frozen, "invalid JSON" becomes a
  *measurable grade*, not a crash; and if you improve the parser, you re-parse at 0 cost.
- **`status` distinguishes "bad output" from "no output".** `ok | truncated | refused | error | unavailable`
  (from `LLMResult`). Only `ok` is graded; any other status → `sut_error` (with the status), not incorrect
  extraction. `truncated` keeps the partial raw `response` frozen for inspection. The judge follows the same
  rule the other way round: a judge reply that isn't `ok` raises (broken instrument ≠ data).
- **`used_fallback` explains weird outputs.** If the primary went down and the fallback (haiku) responded, a
  "bad" case may be bad because of the degraded model, not the prompt. `model` records the one that *actually*
  responded.
- **Run metadata vs. case metadata.** What's the same for the whole run (`run_id`, `date`, model config,
  dataset) goes into the `.meta.json`; what varies per case goes into the `.jsonl`.
- **The `.meta.json` records the whole SUT config**, so two runs can be told apart from their meta alone:
  model + prompt (`system`) + params (`max_tokens`, `output_schema`) + the dataset's identity.
- **The dataset's identity is its content, not its path.** `dataset_sha256` hashes the file with line
  endings normalized (git checks out CRLF on Windows and LF on CI; the same commit must give one hash).
  The path alone can't tell two runs apart if the golden was edited in place; a git commit hash would
  lie when the run is made with uncommitted changes.
- **The SUT's output contract is enforced by the API** (structured outputs, `EXTRACTION_SCHEMA` in
  `runner.py`): the reply is always parseable JSON of that shape. That guarantees *form*, not content:
  a wrong scope still gets through, which is what the eval is for. `parse_error` stays in the grader as
  defense in depth, but is no longer informative.

## Tasks: what the harness gets from each one

The harness is generic: it knows nothing about commits. Each task is a folder
[`tasks/<task>/`](../tasks/commit_extraction/README.md) whose `task.py` gives it these things:

| The harness needs… | `task.py` provides… |
|---|---|
| which prompt to send | `RULES_PATH` → `spec/rules.md` (the SUT's system prompt; editing it changes the SUT) |
| which answer shape to enforce | `OUTPUT_SCHEMA` (structured outputs) |
| which fields to report | `FIELDS` |
| how to build the message for the SUT | `prepare_input(case, upstream_traces)` (`upstream_traces` = a real upstream run in a system eval, `None` otherwise) |
| how to grade one frozen answer | `grade_case(record, judge)` |

Datasets live in `tasks/<task>/datasets/`, and each run is written to `tasks/<task>/runs/<run_id>/`.
The report records who graded it: the judge model and the hash of `task.py` (graders + judge prompt).

## Pieces

| File | Role |
|---|---|
| `dataset.py` | loads a golden set (`tasks/<task>/datasets/golden_vN.jsonl`) → `list[EvalCase]` |
| `runner.py` | sends each case to the SUT with the task's rules and schema; **freezes** `runs/<run_id>/traces.jsonl` + `meta.json` |
| `report.py` | aggregates the task's grades into metrics + per-case table → `report.json` |
| `split.py` | regression / capability from k graded runs → `<golden>.splits.json` next to the golden (not inside it: the dataset hash must not change) |
| `__main__.py` | CLI: `run` and `split`, both with `--task` |
| `_offline.py` | fake SUT and judge for offline tests |

## Running

**Run from the repo root (`genai-platform/`).**

```bash
python -m llm_evals run   --task commit_extraction --dataset golden_v2          # real API (needs a key)
python -m llm_evals run   --task commit_extraction --dataset golden_v2 --fake   # offline smoke, no API spend
python -m llm_evals split --task commit_extraction --dataset golden_v2 --runs <id1> <id2> <id3>
```

Each run goes to `tasks/<task>/runs/<run_id>/` (`traces.jsonl`, `meta.json`, `report.json`; git-ignored).
`--out DIR` changes the base dir (runs go to `DIR/runs/`); `--set PATH` runs an explicit JSONL instead of
a named dataset (used by the error analysis, with `--generate-only`).

## Baseline (real runs, 2026-11-18)

SUT `claude-sonnet-4-6` (fallback `claude-haiku-4-5-20251001`, not used), judge `claude-opus-4-8`,
8 cases, 1 sample per case. Each run folder (traces + meta + report) is kept in
[`baselines/`](../tasks/commit_extraction/baselines/) (the regular `runs/` is git-ignored).

| Run | Change | `parse_error` | `type` | `scope` (judge) | `breaking_change` | `issues` | Cost |
|---|---|---|---|---|---|---|---|
| [0](../tasks/commit_extraction/baselines/run-0-no-format/) | — (prompt asks for "ONLY a JSON object") | **8/8** | n/a | n/a | n/a | n/a | $0.009 |
| [1](../tasks/commit_extraction/baselines/run-1-structured/) | SUT: structured outputs (`EXTRACTION_SCHEMA`) | 0/8 | 87.5% | 87.5% | 100% | 100% | $0.013 |
| [2](../tasks/commit_extraction/baselines/run-2-scope-rule/) | SUT prompt: explicit `scope` rule · golden: 2 cases fixed | 0/8 | 100% | 87.5% | 100% | 100% | $0.016 |

Dataset `dataset_sha256`: runs 0–1 `4410f00d…`, run 2 `21f9cfc8…` (computed after the fact: these
runs predate the field, and their frozen meta is left untouched).

What each run taught:

- **Run 0 — the harness caught a real SUT defect.** The model wrapped every reply in a markdown
  ```` ```json ```` fence despite the prompt; `json.loads` fails, so all 8 cases are `parse_error`.
  A production consumer would break the same way, so the fix belongs in the SUT, not in a more lenient
  grader (that would make the instrument lie).
- **Run 1 — form guaranteed, content measured.** With the schema enforced, every case is graded. The two
  misses turned out to be defects of the **spec and the golden**, not of the model: the golden inferred
  `scope` from the body in one case and refused to in two others, and one case's `type` was ambiguous
  (no prefix; the text reads as a fix, the golden said `feat`). The `scope` judge accepted
  `authentication` ≈ `auth`, which exact-match would have failed.
- **Run 2 — rule written down, golden made consistent.** `scope` = explicit title scope → else inferred
  only if the text names a concrete part of the system → else `null` (a scope that only repeats the
  `type` is `null`). The remaining miss, `fix-inferred-scope` ("config file is missing" → golden
  `config`, model `null`), is a borderline case where the model said `null` in 2 of 3 runs. With one
  sample per case that can't be told apart from noise, and tuning the prompt until it passes would be
  overfitting to 8 cases.

### Golden v2 (2026-12-12)

Re-baseline on [golden v2](../tasks/commit_extraction/datasets/golden_v2.jsonl) (40 cases) with the
spec-based prompt: **k = 3 runs**, kept in
[`baselines/run-3-golden-v2/`](../tasks/commit_extraction/baselines/run-3-golden-v2/). Not comparable with runs
0–2 (golden and prompt both changed; the series is cut here).

| Field | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| `type` | 92.5% | 92.5% | 95% |
| `scope` (judge) | 72.5% | 75% | 72.5% |
| `breaking_change` | 100% | 100% | 100% |
| `issues` | 92.5% | 92.5% | 92.5% |

Split: 26 regression / 14 capability. Reading the 14 capability cases found **2 labeling errors**
(fixed afterwards, so this run no longer matches the current golden: a new baseline is needed) and
real model failures where the spec is clear (PR numbers counted as issues, class names used as
scope). What each baseline file is for: [`baselines/README.md`](../tasks/commit_extraction/baselines/README.md).

### Golden v2, labels fixed (2026-12-23)

**Current reference**, k = 3 runs in
[`baselines/run-4-golden-v2-fixed/`](../tasks/commit_extraction/baselines/run-4-golden-v2-fixed/).
Same SUT as run-3 (prompt, schema, model, inputs). What changed is the measurement: 2 golden labels
(`constructed-06` → `reports`, `angular-5b3ea8a` → `null`) and an explicit granularity criterion in
the `scope` judge prompt.

| Field | Run 1 | Run 2 | Run 3 |
|---|---|---|---|
| `type` | 95% | 92.5% | 92.5% |
| `scope` (judge) | 75% | 75% | 72.5% |
| `breaking_change` | 100% | 100% | 100% |
| `issues` | 92.5% | 92.5% | 92.5% |

40/40 graded in every run, no fallback. Split: 24 regression / 16 capability.

**Two pre-run expectations were not met; the baseline was accepted anyway.** The two relabeled cases
were expected to pass, but the model's answers moved between the two dates:

| Case | Golden | Run-3 answers | Run-4 answers | Run-4 |
|---|---|---|---|---|
| `constructed-06` | `reports` | `reports` ×3 | `null` ×3 | fails 3/3 |
| `angular-5b3ea8a` | `null` | `adev` ×3 | `null`, `null`, `adev` | passes 2/3 |

The requests are the same and the judge isn't involved (a `null` on either side is decided by code).
Whether it is sampling or a change on the serving side can't be told from this data. Re-running until
both passed would have been picking the result.

Moves in the split since run-3:

- `kafka-a5e9e49` → capability: **same answer** (`HttpMetricsCollector`, golden `metrics`), but the
  new judge criterion fails it 3/3. Open: is that what the criterion intends?
- `constructed-03` (`issues`: drops `BILL-210` in 2 of 3) and `Signal-Android-4f91532` (`type`: `chore`
  in 2 of 3) → capability: the model's answers varied.
- `kafka-a3ee9be` → regression: 3/3 now, but 1/3 in run-3. A failure here may be noise.

With k = 3, a case can look stable on one date and flip on another: check the traces before reading a
single regression failure as an alarm.

### Week 2 limits

Known limits of this baseline: 8 hand-written cases, 1 sample per case (no variance reported), judge not
validated against human labels (C-D3). Prompt examples are deliberately **not** taken from the eval set.

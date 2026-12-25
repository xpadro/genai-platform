# The pipeline: tasks as stages of a chain

[← genai-platform](../README.md)

Each folder here is a **task**: one step that an LLM does, with its own rules, golden set and runs.
Tasks can be chained: the output of one stage is the input of the next. Today there are two:

```text
 commit message ──► [stage 1: commit_extraction] ──► metadata ──► [stage 2: changelog] ──► release notes
  (text)                                              (JSON)        (+ the commit texts)       (JSON → markdown)
```

| Stage | Task | Input | Output | Rules | Golden |
|---|---|---|---|---|---|
| 1 | [`commit_extraction`](commit_extraction/README.md) | One commit message (text) | `{type, scope, breaking_change, issues}` | [rules.md](commit_extraction/spec/rules.md) | `golden_v2.jsonl` (40 commits) |
| 2 | [`changelog`](changelog/README.md) | One release: its commits, each with its text and stage-1 metadata | Release notes: entries by area + breaking changes | [rules.md](changelog/spec/rules.md) | `golden_v1.jsonl` (9 releases), **derived** from stage 1's golden |

## Datasets: one per stage, and two "goldens"

Each stage has **its own dataset** (`tasks/<task>/datasets/*.jsonl`). One line = one case, and every
case has the same two parts: an `input` (what the stage receives) and a `golden` (the right answer
**for that stage**).

```text
Stage 1 — commit_extraction/datasets/golden_v2.jsonl   (1 line = 1 commit)
  input:  the commit text
  golden: {type, scope, breaking_change, issues}       ← stage 1's right answer

Stage 2 — changelog/datasets/golden_v1.jsonl           (1 line = 1 release)
  input:  {project, commits: [{case_id, commit_text, metadata}]}
                                          └─ stage 1's golden for that commit, copied by build_golden.py
  golden: {included, areas, breaking, issues}          ← stage 2's right answer (expected facts)
```

Naming rule, to avoid mixing them up:

- **`case.golden` is always the golden of the task being run.** With `--task changelog` it's the
  expected facts of the changelog. Only `grade_case` reads it; the stage never sees it (it would be
  the answer to its own exam).
- **Stage 1's golden, inside the changelog dataset, is no longer called golden**: it's the
  `metadata` of each commit, part of the **input**.

Why stage 2 may receive stage 1's golden (output eval) but must not in a system eval:

- **Output eval** tests stage 2 **alone**: "if stage 1 were perfect, would stage 2 do its job?". To
  simulate a perfect stage 1 we hand it what a perfect stage 1 would answer, i.e. stage 1's golden.
  On purpose: it's a test bench.
- **System eval** reproduces **production**, where there is no golden: stage 2 only gets what stage
  1 really produced. If stage 1's golden slipped in, stage 2 (a writer, not a checker: it can't
  "notice" anything is wrong) would write a correct changelog, the eval would go green, and the
  real chain could still be broken.

## Stage 1 — commit_extraction

**Input** (one case = one commit; sent as is):

```text
refactor(forms): remove string support from min and max validation rules (#68001)

BREAKING CHANGE: `min` and `max` validation rules no longer support string values. ...
PR Close #68001
```

**Output** (JSON, shape enforced by the API):

```json
{"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []}
```

**Where it's written:** `commit_extraction/runs/<run_id>/traces.jsonl`, one line per commit:
`{case_id, input, golden, response, status, model, cost_usd, ...}`. `response` is the output above,
as a string.

## Stage 2 — changelog

**Input** (one case = one release; built by `changelog/task.py` → `prepare_input`):

```json
{"project": "angular",
 "commits": [
   {"case_id": "angular-592a12d",
    "commit_text": "refactor(forms): remove string support from min and max validation rules (#68001)\n\nBREAKING CHANGE: ...",
    "metadata": {"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []}},
   {"case_id": "angular-e36af61",
    "commit_text": "fix(compiler-cli): do not report `prefetch when` ...\n\nFixes #72173",
    "metadata": {"type": "fix", "scope": "compiler-cli", "breaking_change": false, "issues": ["#72173"]}}
 ]}
```

**Where each commit's `metadata` comes from** — the only difference between the two eval modes:

| Mode | `metadata` = | How to run it |
|---|---|---|
| **Output eval** (is stage 2 right on its own?) | The **golden** labels of stage 1 (ideal input) | `--task changelog --dataset golden_v1` |
| **System eval** (is the chain right?) | What a real **stage-1 run** answered: `json.loads(trace["response"])` | `... --upstream-run <stage-1 run_id>` |

In a system eval, a commit whose stage-1 trace isn't usable (`status != "ok"` or a response that
doesn't parse) is left out of the input. Stage 2 never sees the trace's `golden` field.

**Output** (JSON, shape enforced by the API; code renders it to markdown):

```json
{"areas": [
   {"area": "forms",        "entries": [{"case_id": "angular-592a12d", "text": "min and max validators no longer accept strings.", "issues": []}]},
   {"area": "compiler-cli", "entries": [{"case_id": "angular-e36af61", "text": "Fewer false warnings for `prefetch when` triggers.", "issues": ["#72173"]}]}],
 "breaking_changes": [{"case_id": "angular-592a12d", "impact": "Pass numbers, not strings, to min and max validators."}]}
```

**What it's graded against** (the case's `golden`: expected facts derived from stage 1's golden, never from a run):

```json
{"included": ["angular-592a12d", "angular-e36af61", "angular-1348dd1"],
 "areas":    {"forms": ["angular-592a12d"], "compiler-cli": ["angular-e36af61"], "router": ["angular-1348dd1"]},
 "breaking": ["angular-592a12d"],
 "issues":   {"angular-592a12d": [], "angular-e36af61": ["#72173"], "angular-1348dd1": ["#72027"]}}
```

Because the expected facts always come from the golden, a stage-1 error (say `breaking_change: false`)
leaves the output eval green and makes the system eval fail: the blind spot of per-stage evals.

## How the harness runs any stage

The harness ([`llm_evals`](../llm_evals/README.md)) is the same for every stage: it knows nothing
about commits or changelogs. Each task plugs in its own functions. What happens when you run
`python -m llm_evals run --task changelog --dataset golden_v1 [--upstream-run <run_id>]`:

```text
llm_evals/__main__.py
  1. cases = load_cases("tasks/changelog/datasets/golden_v1.jsonl")
       → list[EvalCase(id, input, golden)]; one per line (lines starting with # are skipped;
         tags/provenance/review are dropped)
  2. upstream_traces = traces of <run_id> by case_id     if --upstream-run   (system eval)
                     = None                              otherwise           (output eval)
  3. run(cases, ..., prepare_input=task.prepare_input, upstream_traces=...)
                                   └─ the function itself (no parentheses): the runner calls it
llm_evals/runner.py
  4. for case in cases:
       message = prepare_input(case, upstream_traces)    ← reads case.input, never case.golden
       response = model(rules.md as system prompt, message, OUTPUT_SCHEMA)
       freeze {case_id, input, golden, response, ...} in runs/<run_id>/traces.jsonl
  5. grade_case(trace)                                   ← compares response with case.golden
```

The dataset is **the same file in both modes**; only `--upstream-run` changes:

| Mode | Command (from `genai-platform/`) | `upstream_traces` | `prepare_input` sends |
|---|---|---|---|
| Output eval | `python -m llm_evals run --task changelog --dataset golden_v1` | `None` | `case.input` as is (metadata = stage 1's golden) |
| System eval | `... --upstream-run 2026-12-23T13-55-30-942993` | stage-1 traces of that run | `case.input` with each `metadata` **replaced** by `json.loads(trace["response"])` |

Add `--fake` to try it offline (no API spend). A stage with an upstream declares it
(`UPSTREAM_TASK = "commit_extraction"`), so `--upstream-run` looks for that run in
`commit_extraction/runs/` and `commit_extraction/baselines/`. In stage 1, `upstream_traces` is
always `None` and `prepare_input` returns the commit text as is.

## Inspecting the data without scrolling

The JSONL lines are long. Look at one case and only the fields you need, with `jq`
(changelog datasets start with a `#` comment line, hence the `grep`):

```bash
# stage 1: input and golden of one commit
grep 592a12d tasks/commit_extraction/datasets/golden_v2.jsonl | jq -r .input
grep 592a12d tasks/commit_extraction/datasets/golden_v2.jsonl | jq -c .golden

# stage 1: what a real run answered (response is a string → fromjson)
grep -h 592a12d tasks/commit_extraction/baselines/run-4-golden-v2-fixed/*/traces.jsonl \
  | jq -c '{case_id, status, response: (.response | fromjson)}'

# stage 2: where each golden lives in a release case
grep angular-r1 tasks/changelog/datasets/golden_v1.jsonl \
  | jq -c '{input_keys: (.input|keys), commit_keys: (.input.commits[0]|keys), golden_keys: (.golden|keys)}'
```

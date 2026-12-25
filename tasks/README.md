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
  golden: {included, areas, breaking, issues}          ← stage 2's right answer (facts to check)
```

Naming rule, to avoid mixing them up:

- **`case.golden` is always the golden of the task being run.** With `--task changelog` it's the
  facts to check of the changelog. Only `grade_case` reads it; the stage never sees it (it would be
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

## The contract of a stage: two functions the harness calls

Every task's `task.py` gives the harness the same two functions. These are the only places where
data enters and leaves a stage, so the examples below follow them:

```text
prepare_input(case, upstream_traces) -> message (str)    ← builds what the model receives
grade_case(trace, judge_client)      -> grade (dict)     ← compares the response with the golden
```

- `case` is an `EvalCase(id, input, golden)`: one line of the stage's dataset (`llm_evals/dataset.py`).
- `upstream_traces` is `None` (output eval, and always in stage 1) or, in a system eval, the traces
  of a real run of the previous stage, **keyed by that stage's `case_id`** (one per commit).
- `trace` is one line of this run's `traces.jsonl`, read back from disk (fields below).
- `judge_client` is the LLM client of the judge. Only criteria that need a judge use it (today, just
  `scope` in stage 1).

The runner writes one trace per case between the two functions:

```text
{case_id, message, golden, response, status, stop_reason, model, used_fallback, cost_usd, input_tokens, output_tokens}
          │        │       └─ what the model answered, as a string (JSON inside)
          │        └─ case.golden, copied for grading (the model never saw it)
          └─ what prepare_input returned, exactly as sent (a string). NOT case.input
```

**One name per thing** (code, traces and docs use exactly these):

| Name | What it is |
|---|---|
| `case` | One line of the stage's dataset: `case.input` + `case.golden` |
| `message` | What `prepare_input` returns: the string the model really received (`trace["message"]`). In a system eval it differs from `case.input` |
| `response` | What the model answered, as a string (`trace["response"]`) |
| `golden` | The right answer **for the stage being run** (`case.golden` = `trace["golden"]`). In stage 2 it's a list of facts to check, not a reference text |
| `trace` | One line of `traces.jsonl`: everything about one case in one run |
| `metadata` | Inside a stage-2 case: the stage-1 fields of one commit (stage 1's golden in `case.input`; stage 1's `response` in a system eval `message`) |

## Stage 1 — commit_extraction

**`prepare_input(case, upstream_traces)`.** It gets:

```text
case            = EvalCase(id="angular-592a12d",
                           input="refactor(forms): remove string support from min and max validation rules (#68001)\n\n...",
                           golden={"type": "refactor", "scope": "forms", "breaking_change": True, "issues": []})
upstream_traces = None            (stage 1 has no upstream stage)
```

It returns `case.input` as is. **Message sent to the model:**

```text
refactor(forms): remove string support from min and max validation rules (#68001)

BREAKING CHANGE: `min` and `max` validation rules no longer support string values. ...
PR Close #68001
```

**Model response** (JSON, shape enforced by the API via `OUTPUT_SCHEMA`):

```json
{"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []}
```

**Trace** (`commit_extraction/runs/<run_id>/traces.jsonl`, one line per commit). Real one from run-4:

```json
{"case_id": "angular-592a12d", "message": "refactor(forms): remove string support ...",
 "golden": {"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []},
 "response": "{\"type\":\"refactor\",\"scope\":\"forms\",\"breaking_change\":true,\"issues\":[]}",
 "status": "ok", "stop_reason": "end_turn", "model": "claude-sonnet-4-6", "used_fallback": false,
 "cost_usd": 0.004698, "input_tokens": 1451, "output_tokens": 23}
```

This is also what a stage-2 system eval receives as one entry of `upstream_traces`.

**`grade_case(trace, judge_client)`** returns one of three outcomes. A bad response from the model
gives a grade, never an exception:

```text
{"case_id": "angular-592a12d", "outcome": "graded",
 "fields": {"type": true, "breaking_change": true, "issues": true, "scope": true}}   ← scope may ask the judge
{"case_id": ..., "outcome": "sut_error", "status": "truncated"}                       ← status != "ok"
{"case_id": ..., "outcome": "parse_error"}                                            ← response isn't JSON
```

A trace with `golden: null` (an unlabeled error-analysis sample) raises `ValueError`, so it can't
produce a plausible-looking report.

## Stage 2 — changelog

**`prepare_input(case, upstream_traces)`.** It gets:

```text
case = EvalCase(id="angular-r1",
                input={"project": "angular",
                       "commits": [                                   ← 5 commits in this release
                         {"case_id": "angular-592a12d", "commit_text": "refactor(forms): remove string support ...",
                          "metadata": {"type": "refactor", "scope": "forms", "breaking_change": True, "issues": []}},
                         {"case_id": "angular-e36af61", "commit_text": "fix(compiler-cli): do not report `prefetch when` ...",
                          "metadata": {"type": "fix", "scope": "compiler-cli", "breaking_change": False, "issues": ["#72173"]}},
                         {"case_id": "angular-7932b39", ...  "metadata": {"type": "test", ...}},
                         {"case_id": "angular-1348dd1", ...  "metadata": {"type": "fix", "scope": "router", ...}},
                         {"case_id": "angular-5b3ea8a", ...  "metadata": {"type": "docs", "scope": None, ...}}]},
                golden={...facts to check, below...})
                                       └─ metadata here = stage 1's GOLDEN for each commit (build_golden.py)

upstream_traces = None                                            output eval
                = {"angular-592a12d": {<stage-1 trace, above>},   system eval: the traces of the
                   "angular-e36af61": {...}, ...}                 stage-1 run given in --upstream-run
```

**Where each commit's `metadata` comes from.** This is the only difference between the two eval modes:

| Mode | `upstream_traces` | `metadata` in the message = |
|---|---|---|
| **Output eval** (is stage 2 right on its own?) | `None` | `case.input` as is: stage 1's **golden** labels (ideal input) |
| **System eval** (is the chain right?) | stage-1 traces by `case_id` | `json.loads(upstream_traces[case_id]["response"])`: what stage 1 really answered |

In a system eval, a commit whose stage-1 trace isn't usable (`status != "ok"` or a response that
doesn't parse) is left out of the message. It stays in the golden, so the `inclusion`
criterion fails. Stage 2 never sees the trace's `golden` field, nor `case.golden`.

**Message sent to the model** (what `prepare_input` returns: `case.input` serialized to a JSON
string, with the metadata of the mode in use):

```json
{"project": "angular",
 "commits": [
   {"case_id": "angular-592a12d",
    "commit_text": "refactor(forms): remove string support from min and max validation rules (#68001)\n\nBREAKING CHANGE: ...",
    "metadata": {"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []}},
   {"case_id": "angular-e36af61",
    "commit_text": "fix(compiler-cli): do not report `prefetch when` ...\n\nFixes #72173",
    "metadata": {"type": "fix", "scope": "compiler-cli", "breaking_change": false, "issues": ["#72173"]}},
   ...3 more]}
```

**Model response** (JSON, shape enforced by the API; code renders it to markdown). Only `feat`, `fix`,
`perf`, `revert` and breaking commits appear, so the `test` and `docs` commits are left out:

```json
{"areas": [
   {"area": "forms",        "entries": [{"case_id": "angular-592a12d", "text": "min and max validators no longer accept strings.", "issues": []}]},
   {"area": "compiler-cli", "entries": [{"case_id": "angular-e36af61", "text": "Fewer false warnings for `prefetch when` triggers.", "issues": ["#72173"]}]},
   {"area": "router",       "entries": [{"case_id": "angular-1348dd1", "text": "Every thrown RedirectCommand now triggers a navigation.", "issues": ["#72027"]}]}],
 "breaking_changes": [{"case_id": "angular-592a12d", "impact": "Pass numbers, not strings, to min and max validators."}]}
```

**Trace** (`changelog/runs/<run_id>/traces.jsonl`, one line per release): same fields as in stage 1.
`message` is the JSON **string** above, so in a system eval it shows the metadata stage 1 really
produced. `golden` is `case.golden`, and the run's `meta.json` records `upstream_run` (`null` in an
output eval).

**`grade_case(trace, judge_client)`** compares `response` with the golden (`trace["golden"]`,
derived from stage 1's golden, never from a run):

```json
{"included": ["angular-592a12d", "angular-e36af61", "angular-1348dd1"],
 "areas":    {"forms": ["angular-592a12d"], "compiler-cli": ["angular-e36af61"], "router": ["angular-1348dd1"]},
 "breaking": ["angular-592a12d"],
 "issues":   {"angular-592a12d": [], "angular-e36af61": ["#72173"], "angular-1348dd1": ["#72027"]}}
```

and returns one binary criterion per field (the outcomes `sut_error` and `parse_error` work as in
stage 1):

```text
{"case_id": "angular-r1", "outcome": "graded",
 "fields": {"inclusion": true,    ← every golden commit exactly once, nothing extra
            "areas": true,        ← each listed commit in its golden area (scope as is, or "other")
            "breaking": true,     ← exactly the breaking ones
            "issues": true,       ← each entry cites exactly its commit's issues
            "length": true}}      ← entries ≤ 25 words, impacts ≤ 40
```

Because the golden never comes from a run, a stage-1 error (say `breaking_change: false`
for `angular-592a12d`) leaves the output eval green and makes the system eval fail (`breaking`): the
blind spot of per-stage evals. Pending (Phase 6): `attribute(trace, upstream_traces)` will say, for
each failed fact, whether stage 1 or stage 2 caused it. The harness doesn't call it yet.

## How the harness runs any stage

The harness ([`llm_evals`](../llm_evals/README.md)) is the same for every stage: it knows nothing
about commits or changelogs. Each task plugs in its own functions. What happens when you run
`python -m llm_evals run --task changelog --dataset golden_v1 [--upstream-run <run_id>]`:

```text
llm_evals/__main__.py
  1. cases = load_cases("tasks/changelog/datasets/golden_v1.jsonl")
       → list[EvalCase(id, input, golden)]; one per line (lines starting with # are skipped;
         tags/provenance/review/purpose are dropped)
  2. upstream_traces = {case_id: trace} of <run_id>      if --upstream-run   (system eval)
                     = None                              otherwise           (output eval)
  3. run(cases, ..., prepare_input=task.prepare_input, upstream_traces=...)
                                   └─ the function itself (no parentheses): the runner calls it
llm_evals/runner.py
  4. for case in cases:
       message = prepare_input(case, upstream_traces)    ← reads case.input, never case.golden
       response = model(rules.md as system prompt, message, OUTPUT_SCHEMA)
       write one trace {case_id, message, golden: case.golden, response, ...}
         to runs/<run_id>/traces.jsonl, plus meta.json (model, rules_sha256, dataset_sha256, upstream_run…)
llm_evals/__main__.py
  5. traces = load_traces(run_id)                       ← read the traces back FROM DISK
  6. grades = [task.grade_case(trace, judge) for trace in traces]
  7. report = build_report(grades, task.FIELDS)          → runs/<run_id>/report.json + printed table
```

Steps 5 to 7 read from disk on purpose: you can re-grade a frozen run without paying for the
generation again. `--generate-only` stops after step 4.

The dataset is **the same file in both modes**; only `--upstream-run` changes:

| Mode | Command (from `genai-platform/`) | `upstream_traces` | `prepare_input` sends |
|---|---|---|---|
| Output eval | `python -m llm_evals run --task changelog --dataset golden_v1` | `None` | `case.input` as is (metadata = stage 1's golden) |
| System eval | `... --upstream-run 2026-12-23T13-55-30-942993` | stage-1 traces of that run | `case.input` with each `metadata` **replaced** by `json.loads(trace["response"])`; commits with an unusable trace left out |

Add `--fake` to try it offline (no API spend). A stage with an upstream declares it
(`UPSTREAM_TASK = "commit_extraction"`), so `--upstream-run` looks for that run in
`commit_extraction/runs/` and `commit_extraction/baselines/`.

## Inspecting the data without scrolling

The JSONL lines are long. Look at one case and only the fields you need, with `jq`
(changelog datasets start with a `#` comment line, hence the `grep`):

```bash
# stage 1: input and golden of one commit
grep 592a12d tasks/commit_extraction/datasets/golden_v2.jsonl | jq -r .input
grep 592a12d tasks/commit_extraction/datasets/golden_v2.jsonl | jq -c .golden

# stage 1: what a real run answered (the response is a string → fromjson)
grep -h 592a12d tasks/commit_extraction/baselines/run-4-golden-v2-fixed/*/traces.jsonl \
  | jq -c '{case_id, status, response: (.response | fromjson)}'

# stage 2: where each golden lives in a release case
grep angular-r1 tasks/changelog/datasets/golden_v1.jsonl \
  | jq -c '{input_keys: (.input|keys), commit_keys: (.input.commits[0]|keys), golden_keys: (.golden|keys)}'
```

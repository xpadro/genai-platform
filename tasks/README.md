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

The harness ([`llm_evals`](../llm_evals/README.md)) is the same for every stage. For each case it
calls `task.prepare_input(case, upstream_traces)` to build the message, sends it with the stage's
`rules.md` as the system prompt and its `OUTPUT_SCHEMA`, freezes the answer in `runs/<run_id>/`, and
grades it with `task.grade_case`. A stage that has an upstream declares it (`UPSTREAM_TASK`), so
`--upstream-run` knows where to find those traces.

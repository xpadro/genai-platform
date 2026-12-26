# The pipeline: tasks as stages of a chain

[← genai-platform](../README.md)

Each folder here is a **task**: one step that an LLM does, with its own rules, datasets and runs.
Tasks can be chained: what one stage answers is part of the next stage's input. Today there are two:

```text
 commit message ──► [stage 1: commit_extraction] ──► metadata ──► [stage 2: changelog] ──► release notes
  (text)                                              (JSON)        (+ the commit texts)       (JSON)
```

This is the only document that explains the whole flow. Every step is **one command that reads
files and writes files**: you can open (or `jq`) everything that goes in and comes out.

## Names (one per thing)

| Name | What it is |
|---|---|
| `case` | One line of a dataset: `id` + `input` + `golden` |
| `input` | What the model receives, **as is**: the commit text (stage 1) or a release as JSON (stage 2). Same name and content in the dataset line and in the trace |
| `golden` | The right answer **for the stage being run**. In stage 2 it's a list of facts to check, not a reference text |
| `response` | What the model answered, as a string (JSON inside) |
| `trace` | One line of a run's `traces.jsonl`: everything about one case in one run |
| `metadata` | Inside a stage-2 input: the four stage-1 fields of one commit |
| run | A folder `tasks/<task>/runs/<run_id>/` with `traces.jsonl`, `meta.json` and, once graded, `report.json` |

## The commands

From the repo root. These are all of them; `--fake` (offline, no API spend) is the only flag.

```text
python -m llm_evals generate <task> <dataset.jsonl>   →  tasks/<task>/runs/<run_id>/traces.jsonl + meta.json
python -m llm_evals grade <run_dir>                   →  <run_dir>/report.json
python -m llm_evals split <run_dir> <run_dir> ...     →  <dataset>.splits.json   (regression / capability)

python -m tasks.changelog.build_golden                →  tasks/changelog/datasets/releases.jsonl
python -m tasks.changelog.build_inputs <source>       →  tasks/changelog/datasets/input_golden.jsonl
                                                         or input_run_<run_id>.jsonl
```

`generate` and `grade` are separate on purpose. In between, the run is frozen on disk: you can read
it, grade it again (with a new grader, at no API cost) or feed it to the next stage.

A fake run gets a `-fake` suffix (`runs/2026-12-26T10-00-00-fake/`) and is never committed. All the
other runs are versioned. Runs worth naming are copied to `baselines/` (see its README).

## Stage 1 — commit_extraction

```text
datasets/golden_v2.jsonl ──generate──► runs/R1/traces.jsonl + meta.json ──grade──► runs/R1/report.json
```

**Dataset line** (`tasks/commit_extraction/datasets/golden_v2.jsonl`):

```json
{"id": "angular-592a12d",
 "input": "refactor(forms): remove string support from min and max validation rules (#68001)\n\n...BREAKING CHANGE: ...",
 "golden": {"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []}}
```

**Trace** (`runs/R1/traces.jsonl`, one line per case). Real one from run-4:

```json
{"case_id": "angular-592a12d", "input": "refactor(forms): remove string support ...",
 "golden": {"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []},
 "response": "{\"type\":\"refactor\",\"scope\":\"forms\",\"breaking_change\":true,\"issues\":[]}",
 "status": "ok", "stop_reason": "end_turn", "model": "claude-sonnet-4-6", "used_fallback": false,
 "cost_usd": 0.004698, "input_tokens": 1451, "output_tokens": 23}
```

`input` and `golden` are copied from the dataset line. `response` is what the model answered, kept
as a raw string: a response that isn't JSON is a measurable result (`parse_error`), not a crash.

**Report** (`runs/R1/report.json`): accuracy per field plus one grade per case:

```json
{"case_id": "angular-592a12d", "outcome": "graded",
 "fields": {"type": true, "breaking_change": true, "issues": true, "scope": true}}
```

## Stage 2 — changelog

Stage 2 needs, for each commit of a release, its text and its stage-1 metadata. **Where that metadata
comes from is the only difference between the two eval modes**, and it's decided by which input
file you build, not by the harness:

```text
datasets/releases.jsonl ─┬─ build_inputs commit_extraction/datasets/golden_v2.jsonl ─► input_golden.jsonl     (output eval)
  which commits + golden │    metadata = stage 1's golden labels
                         └─ build_inputs commit_extraction/runs/R1 ─────────────────► input_run_R1.jsonl     (system eval)
                              metadata = what stage 1 answered in run R1

input_golden.jsonl ──generate──► runs/A/ ──grade──► runs/A/report.json   is stage 2 right on its own?
input_run_R1.jsonl ──generate──► runs/B/ ──grade──► runs/B/report.json   is the whole chain right?
```

**Release** (`datasets/releases.jsonl`, built by `build_golden.py` from stage 1's golden). Only which
commits it has and what its changelog must contain:

```json
{"id": "angular-r1", "project": "angular",
 "commits": ["angular-592a12d", "angular-e36af61", "angular-7932b39", "angular-1348dd1", "angular-5b3ea8a"],
 "golden": {"included": ["angular-592a12d", "angular-e36af61", "angular-1348dd1"],
            "areas":    {"forms": ["angular-592a12d"], "compiler-cli": ["angular-e36af61"], "router": ["angular-1348dd1"]},
            "breaking": ["angular-592a12d"],
            "issues":   {"angular-592a12d": [], "angular-e36af61": ["#72173"], "angular-1348dd1": ["#72027"]}}}
```

Only `feat`, `fix`, `perf`, `revert` and breaking commits appear in a changelog, which is why the
`test` and `docs` commits are not in `included`.

**Input file line** (`datasets/input_golden.jsonl` or `input_run_<run_id>.jsonl`, built by
`build_inputs.py`). The release with each commit's text and metadata added; the golden copied as is:

```json
{"id": "angular-r1",
 "input": {"project": "angular",
           "commits": [{"case_id": "angular-592a12d",
                        "commit_text": "refactor(forms): remove string support ...",
                        "metadata": {"type": "refactor", "scope": "forms", "breaking_change": true, "issues": []}},
                       ...4 more]},
 "golden": {...the release's golden, unchanged...}}
```

In `input_run_R1.jsonl`, `metadata` is R1's response for that commit. A commit whose stage-1 trace
isn't usable (`status != "ok"`, or a response that isn't JSON) is left out of its release and listed
in the file's `#` header. It stays in the golden, so the `inclusion` criterion fails. A commit missing
from the source altogether means the wrong source was given, and `build_inputs` stops with an error.

The header also records the source and its sha256, so you can always tell which run fed which file.

**Response** (JSON, shape enforced by the API):

```json
{"areas": [
   {"area": "forms",        "entries": [{"case_id": "angular-592a12d", "text": "min and max validators no longer accept strings.", "issues": []}]},
   {"area": "compiler-cli", "entries": [{"case_id": "angular-e36af61", "text": "Fewer false warnings for `prefetch when` triggers.", "issues": ["#72173"]}]},
   {"area": "router",       "entries": [{"case_id": "angular-1348dd1", "text": "Every thrown RedirectCommand now triggers a navigation.", "issues": ["#72027"]}]}],
 "breaking_changes": [{"case_id": "angular-592a12d", "impact": "Pass numbers, not strings, to min and max validators."}]}
```

**Grade** of one release: one binary criterion per field:

```text
{"case_id": "angular-r1", "outcome": "graded",
 "fields": {"inclusion": true,    ← every golden commit exactly once, nothing extra
            "areas": true,        ← each listed commit in its golden area (scope as is, or "other")
            "breaking": true,     ← exactly the breaking ones
            "issues": true,       ← each entry cites exactly its commit's issues
            "length": true}}      ← entries ≤ 25 words, impacts ≤ 40
```

Because the golden is the same in both input files, a stage-1 error (say `breaking_change: false` for
`angular-592a12d`) leaves the output eval green and makes the system eval fail (`breaking` and
`inclusion`, since a non-breaking refactor is excluded): the blind spot of per-stage evals.

Pending (Phase 6): an `attribute` script that says, for each failed fact, whether stage 1 or stage 2
caused it. It needs `grade` to say which commits failed each criterion first.

## Inside the harness

```text
generate  (llm_evals/runner.py)
  cases = load_cases(dataset)                       one EvalCase(id, input, golden) per line
  for case in cases:
      response = model(rules.md as system prompt, case.input, OUTPUT_SCHEMA)
      write a trace {case_id, input, golden, response, status, ...}   → traces.jsonl
  write meta.json: task, dataset + sha256, model, rules + sha256, schema, fake

grade  (llm_evals/grader.py + report.py)
  read meta.json → which task.py grades it
  for each trace in traces.jsonl:
      status != "ok"          → {"outcome": "sut_error"}
      response isn't JSON     → {"outcome": "parse_error"}
      otherwise               → {"outcome": "graded", "fields": task.grade(response, golden, judge)}
  aggregate (accuracy per field, only over graded cases)  → report.json
```

A run without golden (an error-analysis sample) can be generated but not graded: `grade` refuses it.

**What a task gives the harness** (`tasks/<task>/task.py`):

| Name | What |
|---|---|
| `RULES_PATH` | `spec/rules.md`: the system prompt (editing it changes the SUT) |
| `OUTPUT_SCHEMA` | The response's shape, enforced by the API (structured outputs) |
| `FIELDS` | The graded fields, so the report lists them even when nothing could be graded |
| `grade(response, golden, judge)` | One `True`/`False` per field, from the parsed response and the golden |

## Inspecting the data without scrolling

The JSONL lines are long. Look at one case and only the fields you need, with `jq` (files that
start with `#` comment lines need the `grep -v`):

```bash
# stage 1: input and golden of one commit
grep 592a12d tasks/commit_extraction/datasets/golden_v2.jsonl | jq -r .input
grep 592a12d tasks/commit_extraction/datasets/golden_v2.jsonl | jq -c .golden

# stage 1: what a run answered (the response is a string → fromjson)
grep -h 592a12d tasks/commit_extraction/baselines/run-4-golden-v2-fixed/*/traces.jsonl \
  | jq -c '{case_id, status, response: (.response | fromjson)}'

# stage 2: the metadata each mode gives the same commit
for f in input_golden.jsonl input_run_2026-12-23T13-55-30-942993.jsonl; do
  grep -v '^#' tasks/changelog/datasets/$f \
    | jq -c '.input.commits[] | select(.case_id == "kafka-39872ea") | .metadata'
done

# stage 2: every commit whose metadata differs between the two modes
diff <(grep -v '^#' tasks/changelog/datasets/input_golden.jsonl | jq -c '.input.commits[] | {case_id, metadata}') \
     <(grep -v '^#' tasks/changelog/datasets/input_run_2026-12-23T13-55-30-942993.jsonl | jq -c '.input.commits[] | {case_id, metadata}')
```

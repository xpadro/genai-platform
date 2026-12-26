# Task: changelog (stage 2 of the chain)

[← genai-platform](../../README.md) · [pipeline](../README.md) · harness: [llm_evals](../../llm_evals/README.md) · upstream: [commit_extraction](../commit_extraction/README.md)

**What the SUT does:** from the commits of one release and the metadata stage 1 extracted for each
(`type`, `scope`, `breaking_change`, `issues`), write release notes as JSON: entries grouped by area,
plus a section of breaking changes. Code renders the JSON to markdown; the rubric grades the JSON.

| Folder / file | What's in it |
|---|---|
| [`spec/`](spec/) | `rules.md` (the SUT's prompt) and `labeling.md` (how the golden is built) |
| `task.py` | Output schema, fields and the rubric criteria graded by code (`grade`) |
| `build_golden.py` | Builds `datasets/releases.jsonl`: 9 releases composed on purpose from the commit-extraction golden (which commits each has + its golden, **derived**, never hand-labeled) |
| `build_inputs.py` | Builds the file the harness runs: `releases.jsonl` + each commit's text and stage-1 metadata, from the stage-1 golden or from a stage-1 run |
| `datasets/` | `releases.jsonl`, `input_golden.jsonl` and one `input_run_<run_id>.jsonl` per stage-1 run used. Don't edit by hand: re-run the scripts |
| `runs/` | One folder per run (versioned; `-fake` runs are ignored) |

## Two ways to evaluate it

The only difference is **where each commit's metadata comes from**:

| | Output eval | System eval |
|---|---|---|
| Question | Is stage 2 right on its own? | Is what reaches the user right? |
| Metadata | The golden (ideal stage-1 output) | What a real stage-1 run answered |
| Input file | `datasets/input_golden.jsonl` | `datasets/input_run_<run_id>.jsonl` |
| Analogy | Unit test (stage 1 is a perfect mock) | Integration test (with stage 1 frozen at one run) |

The golden never comes from a run. So if stage 1 marks a breaking change as `false`,
the output eval stays green and the system eval fails: the blind spot of per-stage evals.

```bash
# output eval
python -m tasks.changelog.build_inputs tasks/commit_extraction/datasets/golden_v2.jsonl
python -m llm_evals generate changelog tasks/changelog/datasets/input_golden.jsonl
python -m llm_evals grade tasks/changelog/runs/<run_id>

# system eval, on stage-1 run R1
python -m tasks.changelog.build_inputs tasks/commit_extraction/runs/R1
python -m llm_evals generate changelog tasks/changelog/datasets/input_run_R1.jsonl
python -m llm_evals grade tasks/changelog/runs/<run_id>
```

The harness runs both files the same way: it doesn't know about modes. The run's `meta.json`
records which input file it ran, and that file's `#` header records which stage-1 source fed it.
Step by step, with real data: [tasks/README.md](../README.md#stage-2--changelog).

## Rubric (so far)

Code-graded, one binary criterion each: `inclusion` (every golden commit once, nothing extra),
`areas`, `breaking` (exactly the breaking ones), `issues` (per entry), `length` (≤25 / ≤40 words).
Judge-graded criteria about the text come in Phase 5, after reading real outputs.

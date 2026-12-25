# Task: changelog (stage 2 of the chain)

[← genai-platform](../../README.md) · [pipeline](../README.md) · harness: [llm_evals](../../llm_evals/README.md) · upstream: [commit_extraction](../commit_extraction/README.md)

**What the SUT does:** from the commits of one release and the metadata stage 1 extracted for each
(`type`, `scope`, `breaking_change`, `issues`), write release notes as JSON: entries grouped by area,
plus a section of breaking changes. Code renders the JSON to markdown; the rubric grades the JSON.

| Folder / file | What's in it |
|---|---|
| [`spec/`](spec/) | `rules.md` (the SUT's prompt) and `labeling.md` (how the golden is built) |
| `task.py` | Output schema, rubric criteria graded by code, `prepare_input` (builds the message per mode) and `attribute` (which stage caused a failure) |
| `build_golden.py` | Builds `datasets/golden_v1.jsonl`: releases composed on purpose from the commit-extraction golden; its golden (facts to check) **derived**, never hand-labeled |
| `datasets/golden_v1.jsonl` | 9 releases (Angular, Kafka, Signal, constructed). Don't edit by hand: re-run `build_golden.py` |
| `runs/` | One folder per run (git-ignored) |

## Two ways to evaluate it

The only difference is **where each commit's metadata comes from**:

| | Output eval | System eval |
|---|---|---|
| Question | Is stage 2 right on its own? | Is what reaches the user right? |
| Metadata | The golden (ideal stage-1 output) | A real stage-1 run (`--upstream-run <run_id>`) |
| Analogy | Unit test (stage 1 is a perfect mock) | Integration test (with stage 1 frozen at one run) |

The golden never comes from a run. So if stage 1 marks a breaking change as `false`,
the output eval stays green and the system eval fails: the blind spot of per-stage evals.

```bash
python -m llm_evals run --task changelog --dataset golden_v1                       # output eval
python -m llm_evals run --task changelog --dataset golden_v1 --upstream-run <id>   # system eval
```

The run's `meta.json` records `upstream_run` (null for an output eval).

## Rubric (so far)

Code-graded, one binary criterion each: `inclusion` (every expected commit once, nothing extra),
`areas`, `breaking` (exactly the breaking ones), `issues` (per entry), `length` (≤25 / ≤40 words).
Judge-graded criteria about the text come in Phase 5, after reading real outputs.

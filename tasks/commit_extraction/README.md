# Task: commit extraction

[← genai-platform](../../README.md) · [pipeline](../README.md) · harness: [llm_evals](../../llm_evals/README.md)

**What the SUT does:** given a PR or commit message, return `type`, `scope`, `breaking_change` and
`issues` as JSON. Everything about this task lives in this folder.

| Folder / file | Answers | What's in it |
|---|---|---|
| [`spec/`](spec/README.md) | What are the rules? | `rules.md` (the SUT's prompt) and `labeling.md` (how the golden set is curated) |
| `task.py` | How does the task plug into the harness? | Output schema, fields, graders and the `scope` judge |
| `datasets/` | What do we measure against? | `golden_v1.jsonl` (8 cases), `golden_v2.jsonl` (40 cases), `golden_v2.splits.json` (regression / capability) |
| `runs/` | What happened in each run? | One folder per run: `traces.jsonl`, `meta.json`, `report.json` (versioned; `-fake` runs are ignored) |
| [`baselines/`](baselines/README.md) | What's worth keeping? | Named copies of runs, versioned |
| [`error_analysis/`](error_analysis/README.md) | How did we find out what to measure? | The process, its code and each study |

## Run it

From the repo root:

```bash
python -m llm_evals generate commit_extraction tasks/commit_extraction/datasets/golden_v2.jsonl   # real API (costs cents)
python -m llm_evals grade tasks/commit_extraction/runs/<run_id>                                   # judge for scope only
python -m llm_evals split tasks/commit_extraction/runs/<id1> tasks/commit_extraction/runs/<id2> ...
```

Add `--fake` to `generate` for an offline run with no API spend.

How grading works per field: `type`, `breaking_change` and `issues` by code (exact / set match);
`scope` by an LLM judge (same part with different wording = correct; broader, narrower or different
part = incorrect).

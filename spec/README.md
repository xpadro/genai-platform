# spec — task rules

[← genai-platform](../README.md)

The rules of each task live here, **not in code**: one folder per task, two files.

| File | Read by | What it holds |
|---|---|---|
| `<task>/rules.md` | **the model** (it *is* the SUT's system prompt) and labelers | What each output field means and how to decide doubtful cases |
| `<task>/labeling.md` | **labelers only** | How the golden set is curated: sources, exclusions, the two-expert test |

Why two files: curation policy doesn't help the model answer, and it could hint at what the test
checks. Why one source: the prompt and the labels must follow exactly the same rules; when they
drift, the eval punishes the model for obeying its prompt.

**Editing `rules.md` changes the SUT.** The runner records its content and `rules_sha256` in every
run's `meta.json`. Change one thing per run. Examples in `rules.md` must never be golden cases.

Tasks: [`commit_extraction/`](commit_extraction/) (type, scope, breaking change and issues from a
commit message).

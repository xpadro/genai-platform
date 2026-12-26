# genai-platform

A GenAI platform lab: a learning repo and portfolio. It builds, one competency at a time, what a
real platform would need (an LLM client and a reproducible eval harness); it doesn't run in any
production system. Monorepo, one Python module per topic.

## Modules

| Module | What it does | Docs |
|---|---|---|
| `llm_client` | LLM client on top of the Anthropic SDK: streaming, retries, fallback, timeouts, cost per call | [llm_client/README.md](llm_client/README.md) |
| `llm_evals` | Reproducible eval harness: dataset → runner → graders → report, plus error-analysis and split tools. *Reproducible* = same measurement process, not same output ([what it means](llm_evals/README.md#what-reproducible-means-here)) | [llm_evals/README.md](llm_evals/README.md) |

## What this repo does, in short

An **eval** measures one behaviour of an LLM system: a set of cases with the right answer, plus the
rule that decides whether an answer is right. The **eval harness** (`llm_evals`) is the machinery
that runs an eval end to end: it sends the cases to the system under test, freezes the answers,
grades them and writes a report. How it works, step by step, and the terms used:
[llm_evals/README.md](llm_evals/README.md#how-an-eval-works-in-one-minute).

## Repository layout

Where every input lives and where every result is written. **IN** = input you write or curate
(versioned); **OUT** = produced by a run; *(ignored)* = not committed to git.

```text
genai-platform/
├── llm_client/                         code · how to call the model
├── llm_evals/                          code · the GENERIC eval harness (any task)
├── tasks/
│   └── commit_extraction/              everything about one task, in one folder
│       ├── task.py                         its plugin for the harness: rules, schema, fields, grade()
│       ├── spec/                           rules.md (the SUT's prompt) · labeling.md (golden curation)
│       ├── datasets/                       golden sets + splits
│       ├── runs/<run_id>/                  output of each run (versioned; -fake runs ignored)
│       ├── baselines/                      runs worth keeping (versioned)
│       └── error_analysis/                 how we found out what to measure
│   └── changelog/                      stage 2 of the chain: release notes from stage-1 metadata
│   (tasks/README.md: the whole pipeline, stage by stage, with real inputs and outputs)
├── examples/real_run.py                a single real call to the client
└── tests/                              unit + offline end-to-end tests (no API spend)
```

**Flow of one eval run:** `python -m llm_evals generate <task> <dataset.jsonl>` → frozen
`tasks/<task>/runs/<run_id>/traces.jsonl` + `meta.json` → `python -m llm_evals grade <run_dir>` →
`report.json`. Runs worth naming are copied to `tasks/<task>/baselines/`. The whole flow, both stages:
[tasks/README.md](tasks/README.md).

## Getting started

### 1. Set up the virtual environment

```bash
python3 -m venv .venv
source .venv/bin/activate          # macOS/Linux
# Windows: .venv\Scripts\activate (cmd)  ·  source .venv/Scripts/activate (Git Bash)
pip install -e ".[dev]"
```

> If `python` resolves to Python 2 on your machine (you'll see a
> `Non-ASCII character` SyntaxError), use `python3` or call the venv binary
> directly: `.venv/bin/python ...`.

### 2. Run the unit tests (no API cost)

```bash
python -m pytest -q                # SDK and LLM are faked — no API calls, no spend
```

### 3. Real runs (hit the API, cost a few cents)

You need an API key from the [Claude Console](https://console.anthropic.com) (API usage is
billed separately; a Claude Pro/Max subscription does not include it). Put it in a `.env`
file at the repo root (already gitignored):

```bash
ANTHROPIC_API_KEY=sk-ant-...
```

`examples/real_run.py` and `python -m llm_evals generate|grade ...` load it automatically via
`python-dotenv` (installed with the `dev` extra). A variable already exported in your shell
takes precedence over the `.env` value.

Then run the example. **If your shell sets `ANTHROPIC_BASE_URL`** (e.g. a corporate
proxy that intercepts the Anthropic SDK), override it to reach the public API
directly — otherwise your request is routed to that proxy and may be blocked:

```bash
ANTHROPIC_BASE_URL=https://api.anthropic.com python examples/real_run.py
```

If `ANTHROPIC_BASE_URL` is not set in your environment, you can drop that prefix.

## Where to read more

| Doc | Explains |
|---|---|
| [llm_client/README.md](llm_client/README.md) | Client contract (`status`), design trade-offs, known risks |
| [llm_evals/README.md](llm_evals/README.md) | Terms (eval, harness, SUT), how an eval works, what "reproducible" means, CLI, baseline history |
| [tasks/README.md](tasks/README.md) | **The pipeline**: the stages, and the exact input and output of each |
| [tasks/commit_extraction/README.md](tasks/commit_extraction/README.md) | The task and the map of its folder |
| [tasks/changelog/README.md](tasks/changelog/README.md) | Stage 2 of the chain; output eval vs system eval (two input files) |
| [tasks/…/spec/README.md](tasks/commit_extraction/spec/README.md) | Why `rules.md` and `labeling.md` are separate |
| [tasks/…/baselines/README.md](tasks/commit_extraction/baselines/README.md) | What a baseline is for and what each of its files serves |
| [tasks/…/error_analysis/README.md](tasks/commit_extraction/error_analysis/README.md) | The error-analysis process and its studies |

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
├── llm_client/                  code · LLM client (streaming, retries, fallback, cost)
├── llm_evals/                   code · eval harness: dataset → runner → graders → report (CLI: python -m llm_evals)
├── spec/                        IN  · task rules, one folder per task
│   └── commit_extraction/
│       ├── rules.md                   the SUT's system prompt (editing it changes the SUT)
│       └── labeling.md                how the golden set is curated (for labelers; not sent to the model)
├── data/
│   ├── datasets/                IN  · what we measure against, one folder per task
│   │   └── commit_extraction/
│   │       ├── golden_v1.jsonl        8 hand-written cases (Week 2)
│   │       ├── golden_v2.jsonl        40 cases: real + constructed, labeled per spec
│   │       └── golden_v2.splits.json  regression / capability per case (separate: the golden's hash doesn't change)
│   ├── runs/                    OUT · one folder per run: <run_id>/traces.jsonl, meta.json, report.json   (ignored)
│   ├── baselines/               OUT · runs worth keeping: a named copy of a runs/<run_id>/ folder (versioned)
│   │   ├── run-0-no-format/
│   │   ├── run-1-structured/
│   │   └── run-2-scope-rule/
│   └── error_analysis/          one self-contained folder per study
│       └── commit_extraction-2026-12/
│           ├── sample.jsonl           IN  · 40 sampled real commits, tagged random / targeted (+ sample.meta.json)
│           ├── runs/<run_id>/         OUT · traces generated without grading (--generate-only)
│           ├── notes.jsonl            IN  · open-coding notes, one per trace (run_id + case_id)
│           └── taxonomy.md            IN  · failure taxonomy from the axial coding
├── examples/real_run.py         a single real call to the client
└── tests/                       unit + offline end-to-end tests (no API spend)
```

**Flow of one eval run:** `data/datasets/<task>/golden_vN.jsonl` + `spec/<task>/rules.md` → runner →
`data/runs/<run_id>/traces.jsonl` (frozen) → graders → `data/runs/<run_id>/report.json`. Runs worth keeping
are copied to `data/baselines/`.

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

`examples/real_run.py` and `python -m llm_evals run` load it automatically via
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
| [llm_evals/README.md](llm_evals/README.md) | Harness flow, how the pieces relate, CLI, baseline history |
| [spec/README.md](spec/README.md) | Where the task rules live and why `rules.md` and `labeling.md` are separate |
| [data/baselines/README.md](data/baselines/README.md) | What a baseline is for and what each of its files serves |
| [data/error_analysis/…/README.md](data/error_analysis/commit_extraction-2026-12/README.md) | The error-analysis study: sample, notes, taxonomy |

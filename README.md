# genai-platform

GenAI platform lab (a learning portfolio). Monorepo with one module per topic.

## Modules

- **`llm_client`** — production-ready LLM client layer on top of the Anthropic SDK
  (streaming, retries, fallback, timeouts, cost/token observability). Documented below.
- **`llm_evals`** — reproducible eval harness (`dataset → runner → grader → report`).
  Runs end-to-end against the real API; baseline and what it taught in
  [`llm_evals/README.md`](llm_evals/README.md#baseline-real-runs-2026-11-18).

## Repository layout

Where every input lives and where every result is written. **IN** = input you write or curate
(versioned); **OUT** = produced by a run; *(ignored)* = not committed to git.

```text
genai-platform/
├── llm_client/                  code · production LLM client (streaming, retries, fallback, cost)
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

---

## llm_client

A production-ready LLM client layer on top of the Anthropic SDK. Not a bare
`messages.create()` call: it's everything around it —streaming, retries, fallback,
timeouts and cost/token observability— that keeps a workflow from falling over
when the provider returns a 429/529 under load.

## Why it exists

Every production GenAI system rests on a reliable, observable client layer.
Without one, RAG, agents and evals are built on sand. This repo is the first
brick of a future *model gateway*.

## Running locally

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

### 3. Real run (hits the API, costs a few cents)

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

## Contract

`ProductionLLMClient.complete()` **never** propagates a network/SDK exception
upward. It always returns an `LLMResult` with a `status`:

| status | meaning |
|---|---|
| `ok` | **complete** response (primary or fallback); `stop_reason` end_turn / stop_sequence |
| `truncated` | the model hit `max_tokens`: `text` is a **partial** answer (kept; the caller decides) |
| `refused` | the model declined (`stop_reason="refusal"`; category in `reason`) |
| `error` | **permanent** error (400/401/403/404/422): the request must be fixed |
| `unavailable` | primary retries **and** fallback exhausted: graceful degradation |

## Design decisions & trade-offs

- **Only transient errors are retried** (429, 529, connection errors). Permanent
  ones fail fast: retrying them returns the same error and burns latency/money.
- **Fallback fires only on transient errors**, not permanent ones (another model
  won't fix a malformed prompt).
- **HTTP 200 is not "ok".** A reply cut at `max_tokens` or a refusal arrives as a
  successful response; mapping it to `ok` would let callers treat a partial answer
  as a complete one (in the eval harness, a truncated judge verdict was silently
  graded "incorrect"). Neither is retried nor sent to the fallback: truncation is
  fixed by the caller (raise `max_tokens` / tighten the prompt), a refusal is a
  policy decision. The raw `stop_reason` is kept on every result.
- **`max_retries` is configurable (default 3).** More retries = more resilience but
  worse tail latency (p99): each retry adds wait + a new call.
- **Explicit timeout (default 30s).** Short protects p99 but kills legitimately slow
  calls; long avoids false negatives but leaves the workflow hanging.
- **Cost uses dated prices** (`pricing.py`, verified 2026-06-30). Unknown model →
  cost 0 (we don't invent prices). Prices change: re-check them.

## Known risks (what it does NOT solve yet)

- **Falling back to a cheaper model can silently degrade quality.** For a *quality
  gate* (e.g. code review) this is dangerous: better `unavailable` + human review
  than a worse review treated as trustworthy. Per-task fallback policy is future work.
- **The trace logs the full `LLMResult`**: it must not include PII in `text` in a
  real environment (pending, C-E6).
- Cost is per *request*, not per *workflow*: aggregation by business unit is built
  on top (C-F1).

## How it's evaluated

- `tests/test_retries.py` — transient on primary → fallback → `ok`; primary ok marks
  `used_fallback=False`.
- `tests/test_degradation.py` — primary + fallback both fail → `unavailable` (no
  exception); permanent → `error` without trying the fallback.
- `tests/test_cost.py` — correct cost; cache read = 0.1× of base input; unknown
  model costs 0.
- CI (`.github/workflows/ci.yml`) runs the suite on every push/PR.

## Real run (end-to-end trace)

Output of `python examples/real_run.py` against `api.anthropic.com` (2026-08-25):

```text
INFO HTTP Request: POST https://api.anthropic.com/v1/messages "HTTP/1.1 200 OK"
INFO trace {'text': 'Hello', 'model': 'claude-sonnet-4-6', 'status': 'ok',
            'input_tokens': 22, 'output_tokens': 4, 'cache_read': 0, 'cache_write': 0,
            'latency_s': 1.338, 'cost_usd': 0.000126, 'used_fallback': False, 'reason': None}
----------------------------------------
status     : ok
model      : claude-sonnet-4-6
text       : Hello
in/out tok : 22 / 4
latency_s  : 1.338
cost_usd   : 0.000126
```

The structured trace (tokens, per-call cost, latency, `used_fallback`) is the seed
of tracing (C-E1) and cost budgeting (C-F1).

## Next version

Per-task fallback policy, async for concurrency, real prompt-caching
instrumentation (C-A4), and PII redaction in the trace (C-E6).

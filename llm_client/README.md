# llm_client

[← genai-platform](../README.md)

An LLM client layer on top of the Anthropic SDK, built the way a production one would be. Not a bare
`messages.create()` call: it's everything around it —streaming, retries, fallback,
timeouts and cost/token observability— that keeps a workflow from falling over
when the provider returns a 429/529 under load.

## Why it exists

Every production GenAI system rests on a reliable, observable client layer.
Without one, RAG, agents and evals are built on sand. This repo is the first
brick of a future *model gateway*.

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

Output of `python examples/real_run.py` (from the repo root) against `api.anthropic.com` (2026-08-25):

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

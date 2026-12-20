# Error analysis — failure taxonomy (run `2026-12-01T17-39-17-956508`)

Output of the axial coding over the open-coding notes in `notes.jsonl` (2026-12-07).

- **Sample:** 40 real commits (`sample.jsonl`): 32 `random` (Angular 11, Kafka 7, systems 7,
  testing-webapp 7) + 8 `targeted` (Angular). SUT: `claude-sonnet-4-6`, Week 2 prompt with the
  `scope` rule. 40/40 `status=ok`.
- **Read:** 38 traces (2 skipped: learning repo). Frequencies are computed over the **random** part
  only (30 read); targeted commits were picked on purpose and would inflate rare failures.
- **Stopped at saturation:** the last batches added almost no new categories.

## Categories

| Category | Traces | Random (of 30) | Targeted (of 8) | Where it goes |
|---|---|---|---|---|
| **A. PR number taken as an issue** (`(#N)` / `PR Close #N`) | #8 angular-9622da8, #33 angular-592a12d | 1 | 1 | Spec (define `issues`) + golden dimension `refs` |
| **B. Documentation change classified as `fix`** (Javadoc) | #16 kafka-06f5d49, #17 kafka-b865378 | 2 | 0 | SUT / spec (docs vs fix) |
| **C. Inferred scope at the wrong granularity** (class name instead of area) | #18 kafka-a5e9e49 | 1 | 0 | Spec (scope granularity) |
| **D. Title type turned into scope** (`build:` → scope `build`) | #36 angular-b6517a6 | 0 | 1 | Spec (types outside the enum) |
| **E. Ambiguous case: learning repo** | #23 systems-9aa9dba | 1 | 0 | Dataset policy: out of the golden |
| Correct | the rest | 25 | 6 | — |

## Spec gaps (general notes)

1. **Scope granularity:** the package/module name exactly as written in the title, not normalized
   to a general area; and what to do when the scope is inferred.
2. **`breaking_change`:** text alone can't tell whether a change breaks compatibility; breaking =
   the commit declares it explicitly.
3. **`issues`:** tickets the change resolves vs any reference; PR numbers don't count.
4. **Types outside the enum** (`build`, `ci`, `perf`…).
5. **Learning repos** (systems, testing-webapp): `type` has no clear answer → out of the golden v2;
   poor inputs will come from a real product repo (`signalapp/Signal-Android`).

## Positive finding

No `breaking_change` failure: both real ones (#33, #34) detected and neither trap (#35, #36) fell.
Candidates for the **regression** split.

## Reading

Almost every failure is a **spec gap**, not a clear model error (A and D fully, C partly). Only B
is a model error the current spec could already prevent. Same lesson as Week 2: the spec fails
first.

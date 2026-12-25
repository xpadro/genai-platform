# Labeling policy — changelog golden set

For whoever builds the golden set. **Not sent to the model**: the SUT only receives `rules.md`.

## What a case is

A case is **one release**: a group of 4–6 commits **from the same repository**, taken from the
commit-extraction golden set (`tasks/commit_extraction/datasets/golden_v2.jsonl`). Each commit keeps
its `case_id` from that golden, so a failure can be traced to the commit and, in a system eval, to
the stage that caused it.

## Derived, not hand-labeled

The golden of a release (the facts to check) is **derived by code** from the commit-extraction golden labels
and `rules.md`, never written by hand:

- which commits must appear (`feat`, `fix`, `perf`, `revert`, or breaking);
- the area of each one (its golden `scope`, or `other` if `null`);
- which ones go in `breaking_changes`;
- the issues of each entry.

If a commit-extraction label is fixed, the changelog golden is regenerated from it: the two goldens
can't disagree. There is no reference text: entry wording is graded by the rubric, not compared.

## How releases are composed

Built on purpose, not at random, so every rule is exercised:

- releases with **real breaking changes** (including a breaking commit whose type isn't `feat` or `fix`);
- releases with a **trap** (a commit that mentions "breaking" without being one) and no breaking change;
- releases with **no breaking change** at all (`breaking_changes` must be `[]`);
- releases with **commits that must be left out** (`docs`, `test`, `ci`, `build`, `chore`, non-breaking `refactor`);
- releases with **commits without scope** (they go to `other`).

## Known limit

About 8 releases: enough to show how the chain behaves (output eval vs system eval), not to measure
this stage with statistical precision.

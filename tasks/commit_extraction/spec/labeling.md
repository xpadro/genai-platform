# Labeling policy — commit extraction golden set

For whoever labels the golden set. **Not sent to the model**: the SUT only receives `rules.md`.
Labels apply `rules.md` exactly; this file covers how the golden set is curated.

## Sources

- Real commits from product repositories, tagged with their provenance (`repo` + `sha`).
- Constructed cases (dimensions × tuples) only to cover what real commits lack; tagged with the
  tuple they come from.
- **Excluded: learning / sample repositories** (e.g. `xpadro/systems`, `xpadro/testing-webapp`).
  Their purpose is to learn, so the `type` of a commit has no clear answer (feature, docs and chore
  are all defensible). Such cases measure noise, not the model.
- Examples written in `rules.md` must never be golden cases (it would leak the answers).

## Every case

- Label **all** fields, applying `rules.md`.
- **Two-expert test:** two people labeling it independently would reach the same answer. If not:
  write the missing rule in `rules.md`, accept several valid answers in the grader, or drop the
  case if it is rare.
- **Reference solution:** passing the golden label through the grader must pass.
- The case `id` says where it comes from or what it tests, never what the answer is.
- When the text alone can't decide a field (e.g. whether a commit is breaking without reading the
  diff), the label follows what the text declares, as `rules.md` says; don't use knowledge the
  model can't see.

## Disagreements

When two labels disagree, the rule that settles it goes into `rules.md` (not into someone's head),
and the affected cases are relabeled.

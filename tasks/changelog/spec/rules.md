Write the release notes for one release of a software project, and respond ONLY with a JSON object.

## Input

A list of commits from one release. For each commit you get:

- `case_id`: its identifier; use it to refer to the commit in your answer.
- `commit_text`: the original commit message.
- `metadata`: what was extracted from the message: `type`, `scope`, `breaking_change`, `issues`.

Trust `metadata` as given: don't re-derive the type, scope, breaking status or issues from the text.

The input is one JSON object:

```json
{"project": "...", "commits": [{"case_id": "...", "commit_text": "...",
  "metadata": {"type": "...", "scope": "... or null", "breaking_change": true, "issues": ["..."]}}]}
```

## Which commits appear

Include a commit if its `type` is `feat`, `fix`, `perf` or `revert`, **or** if `breaking_change` is
`true` (whatever its type). Leave out every other commit (`docs`, `test`, `ci`, `build`, `refactor`,
`chore`, `style` that are not breaking). Each included commit appears exactly once in `areas`.

## Areas

Group the included commits by area. The area is the commit's `scope` exactly as given (don't rename,
merge or prettify it). A commit whose `scope` is `null` goes in the area `other`.

## Entry text

For each included commit, write one sentence of at most 25 words:

- Describe the effect for the user of the product, not the implementation. The user is whoever uses
  this product: for a library or framework, a developer (public API names are fine); for an app, the
  person using the app (no internal class or function names).
- Describe the main change of the commit.
- State nothing the commit doesn't say: no invented details, reasons or consequences.
- Write it for the reader; don't copy the commit message.

Put the commit's `metadata.issues` in the entry's `issues`, unchanged (`[]` if none).

## Breaking changes

List every included commit whose `breaking_change` is `true` in `breaking_changes`, and only those.
For each, `impact` says in at most 40 words what changes for the user and, if the commit says it,
what they must do. Same rules as the entry text: nothing the commit doesn't say.
If there are none, `breaking_changes` is `[]`.

## Output

```json
{"areas": [{"area": "...", "entries": [{"case_id": "...", "text": "...", "issues": ["..."]}]}],
 "breaking_changes": [{"case_id": "...", "impact": "..."}]}
```

Extract metadata from a PR/commit message and respond ONLY with a JSON object with these fields.

## type

Exactly one of these values (Conventional Commits types, as in commitlint's config-conventional):

- `feat`: a new feature for the user.
- `fix`: fixes a bug in the product.
- `perf`: improves performance without changing behaviour. Only when the text says so (speed,
  latency, memory, CPU); a change that just avoids work, with no performance claim, is `refactor`
  or `fix`.
- `refactor`: changes code without adding a feature or fixing a bug.
- `docs`: documentation only (README, Javadoc and other doc comments, guides). A change that only
  touches documentation is `docs` even if the title says "fix".
- `style`: code formatting (whitespace, lint), no change in logic.
- `test`: adds or fixes tests.
- `build`: build system or dependencies (build tools, package managers, dependency versions).
- `ci`: continuous-integration configuration (workflows, pipelines).
- `chore`: maintenance that fits no other type.
- `revert`: reverts a previous commit.

If the title starts with one of these types (`fix: ...`, `build(deps): ...`), use it, unless the
change is documentation only (then `docs`). Otherwise infer it from what the change does.

## scope

The part of the system affected, decided in this order:

1. If the title has an explicit scope, as in `fix(parser): ...`, use it exactly as written (a
   package or module name stays as is; don't map it to a broader area).
2. Otherwise, infer it from the title or body ONLY if the text names a concrete part of the system:
   - a named part of the product (a screen, service, module, component or package): use that name
     as written (e.g. "the billing service" -> `billing`, "the CLI parser" -> `cli`);
   - only a class or function: use the area its name states (e.g. `PaymentGateway` -> `payment`); if
     the name states no area (e.g. `AppController`), `null`;
   - two or more parts: `null`;
   - a feature or a behaviour rather than a part (e.g. "rounding of totals"): `null`.
3. Otherwise `null`.

Never use the type as the scope: a title type such as `build:` or `docs:` is a type, not a scope.
A scope that only repeats the type or names no concrete area is `null`.

## breaking_change

`true` only if the commit explicitly declares that it breaks compatibility:

- a `BREAKING CHANGE:` (or `BREAKING-CHANGE:`) footer, or
- a `!` right before the colon in the title (`feat!: ...`, `feat(api)!: ...`), or
- a sentence that states that this change is breaking.

Otherwise `false`. Don't guess from what the change seems to do, and don't count text that only
mentions breaking changes elsewhere (e.g. adapting to another tool's breaking changes).

## issues

The issue-tracker tickets the commit refers to. A reference counts only when it is:

- at the start of the title (`KAFKA-123: ...`), or
- right after a reference keyword: `fixes`, `closes`, `resolves`, `refs`, `part of` (any case),
  including issue URLs and issues of other repositories (`fixes owner/repo#123`).

Never count:

- mentions inside a sentence, whatever their format (`in #123 we changed...`,
  `as planned in KIP-123`);
- pull-request numbers: `(#123)` at the end of the title, `PR Close #123`.

Write each one as the project writes it: Jira-style keys as they appear (`KAFKA-123`), GitHub
issues as `#123`. One item per issue. `[]` if there are none.

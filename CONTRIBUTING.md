# Contributing

> **Scope:** this guide covers the golden reference code (`packages/`, `repos/`, `spectral/`,
> `tools/`, `docs/`). For the Heineken training material (`v3-*.md`, `training/`, `client/`),
> keep `uv run pytest training/day1/tests` green and update the slide sources in
> `training/*/slides/` rather than editing a rendered copy.

The golden code is the standard, not just an implementation of it. A change here changes
how every integration the team builds from now on looks, so the review bar is a
little higher than for an ordinary service — and the automation is there to make
that bar cheap rather than tedious.

## Before anything else

```bash
make install        # Windows: .\make.ps1 install
make check          # the same gates CI runs, in the same order
```

`make check` is the contract between you and CI. If it passes and CI fails, that is
a bug in the gate configuration and worth reporting.

## Branching and merging

Trunk-based. Short-lived branches into `main`, squash merge, linear history.

- Branch names: `feat/short-description`, `fix/short-description`, `docs/…`, `chore/…`.
- **Conventional Commits** on the squash title — `release-please` builds the
  changelog and the tags from them, so a sloppy title becomes a sloppy release note.
  Breaking changes get a `!`: `feat(orders)!: replace total with totals`.
- Keep branches under a couple of days. A long-lived branch against a repo that
  three other repos depend on is a merge conflict with a countdown on it.

## The rules that are actually enforced

These are gates, not guidance. They fail the build.

| Rule | Gate |
|---|---|
| `ruff`, `ruff format`, `mypy --strict` are clean | 1 |
| No secret reaches a commit | 2 (gitleaks) |
| Coverage stays above 85% | 3 |
| The committed contract matches the code | 4 |
| The contract follows the [shared style guide](spectral/dbb.yaml) | 5 |
| No breaking change without the `breaking-change-approved` label | 6 |
| Every deprecated operation has a dated register entry | 6a |
| The service does nothing its contract does not describe | 8 |
| `Makefile` and `make.ps1` offer the same targets | `check_task_parity.py` |

## Changing the contract

The committed contract is the reviewed artifact. Regenerate it in the same commit as
the change:

```bash
make contract
```

**Additive changes** — a new operation, a new optional field, a new enum value on an
output — need nothing else.

**Breaking changes** need three things, in this order:

1. A reason that survives being said out loud. "Tidier" is not one.
2. An entry in `contracts/deprecations.yaml` with a **sunset date you intend to
   keep**. On that date the build starts failing until the operation is removed.
3. The `breaking-change-approved` label, which is permanent and visible in the PR.

If you can make it additive instead, make it additive instead.

## Writing code here

**Comments explain *why*.** The code says what it does. A comment that restates the
line above it is noise; a comment saying why the obvious approach was rejected is
the most valuable thing in the file. This repo is read far more than it is written —
by people learning from it — so a paragraph explaining a trade-off is worth more
here than almost anywhere else.

**Layer boundaries are not negotiable.**

- `domain/` imports no framework. Not FastAPI, not SQLAlchemy, not Pydantic.
- `repositories/` is the only place SQL exists.
- `api/` depends on repository *protocols*, never on an implementation.

If a change needs one of these relaxed, the change is in the wrong layer.

**Errors raise `PlatformError` subclasses** with codes from the shared taxonomy.
Nothing returns a bare `HTTPException`; `tests/unit/test_error_envelope.py` will
catch it if you try.

**New configuration** goes in three places or none: `.env.example` with a comment,
the settings model with a `description`, and the Terraform if the deployed service
needs it.

## Writing tests

- A test that cannot fail is not a test. Write it, watch it fail, then fix the code.
- Unit tests use the in-memory repositories and the real routers. Fast enough to run
  on save.
- If you add behaviour to a repository, add the assertion to **both** suites. The
  duplication between `tests/unit` and `tests/integration` is deliberate: it is what
  proves the in-memory doubles are faithful.
- Test names say what is true, not what is called:
  `test_placed_order_cannot_be_edited`, not `test_add_line_2`.

## Writing an ADR

If a change makes a decision the next person would otherwise have to reverse-
engineer, write one: `docs/adr/NNNN-short-title.md`, following the existing shape —
context, decision, consequences, and what would change our mind.

The test is simple: **if someone could reasonably undo this change because they do
not know why it was made, write the ADR.** Three paragraphs now, an afternoon saved
later.

## Reviewing

- Read the contract diff first. It is what consumers will see.
- Ask why, not just what. A PR that passes every gate can still be the wrong shape,
  and the gates cannot tell you that.
- Approving a change to `spectral/`, `packages/integration-platform/` or
  `.github/workflows/` is approving it for all three repos and for everything built
  from them. CODEOWNERS requires two reviewers there for that reason.

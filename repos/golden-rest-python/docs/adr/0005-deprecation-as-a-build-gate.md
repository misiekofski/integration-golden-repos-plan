# ADR 0005 — Deprecation is a build gate, not a policy document

- **Status**: Accepted
- **Date**: 2026-10-01
- **Decides**: [`docs/02-repo-rest.md`](../../../../docs/02-repo-rest.md), "Versioning and deprecation, enforced"

## Context

Every organisation has a deprecation policy. Most have operations marked deprecated
years ago and still served, because nothing ever forced the issue.

The failure is not carelessness. It is that marking something deprecated and
*committing to a removal date* are separate acts, and only the first is cheap.

## Decision

Make them the same act, and make the commitment executable.

1. `contracts/deprecations.yaml` is the register: operation, deprecated-on, sunset-on,
   replacement, reason.
2. `@deprecated_operation` reads that file and emits RFC 8594 `Deprecation` and
   `Sunset` headers plus a `Link` to the replacement. Telling callers is therefore not
   a separate task that can be skipped.
3. `scripts/check_deprecations.py` fails the build when register and contract disagree:
   - an operation is `deprecated: true` in the spec with no register entry;
   - a register entry names an operation not marked deprecated;
   - a register entry names an operation that no longer exists;
   - **an entry's sunset date has passed while the operation is still served.**

That last rule is the point. On the sunset date, the build goes red. Removing the
operation, or moving the date with a changelog entry and a conversation, are then the
only two options — and both are deliberate.

## Consequences

- A deprecation cannot be announced without a date. This is the intended friction: if
  you cannot say when it goes, you have not decided to remove it.
- The build will one day break for a reason that is nobody's fault and on nobody's
  sprint. That is the mechanism working, not failing; the runbook says what to do.
- Overriding a *breaking* change (as opposed to a sunset) needs the
  `breaking-change-approved` label plus a register entry, so the override is visible in
  the PR rather than in somebody's memory.

## Why this is in the training

It is the clearest example in the programme of governance implemented as a build gate
instead of a policy document, and it is about fifty lines of code. The transferable
idea is not "use this script" — it is that a policy nothing enforces is a policy
nothing enforces.

# ADR 0003 — API versioning: URL major version, additive within it

- **Status**: Accepted
- **Date**: 2026-10-01
- **Decides**: [`docs/01-shared-conventions.md`](../../../../docs/01-shared-conventions.md) §7

## Context

Three candidates: a URL major version (`/v1/`), a media-type parameter
(`Accept: application/json; version=1`), or a custom header.

## Decision

**URL major version**, `/v1/`. Within a major version, changes are additive only.

A `/v2/` exists in this repo with exactly one operation, so the migration story is
code rather than a slide. Its breaking change is real and representative: v1's `total`
is a single string; v2 replaces it with `totals { net, tax, gross }`, because
tax-exclusive pricing could not be added to v1 without breaking every consumer that
reads `total`.

That is the bar for a major version. "It felt like time for a v2" is not.

## Why not the alternatives

**Media-type versioning** is more correct by REST orthodoxy and worse in practice: it
is invisible in a browser, in a log line, in a gateway routing rule, and in a curl
command somebody pastes into a ticket. Each of those is a place where a person has to
work out which version produced the response, and the URL answers without being asked.

**A custom header** has the same problem and is not even conventional.

## Consequences

- The same resource has two URLs across a major version boundary. Accepted; the
  alternative is a resource whose representation depends on an invisible input.
- v1 and v2 **share** the domain and repository layers. Only `schemas/` and the routers
  differ. If a v2 ever needs its own copy of a business rule, the version boundary has
  been drawn in the wrong place, and that is the bug to fix.
- `oasdiff` sees v2's paths as additions, so shipping it does not trip the
  breaking-change gate. Changing v1's `total` in place *would*, which is exactly what
  the Module 1 lab does on purpose to watch CI go red.
- Deprecating an operation is a tracked commitment, not a comment: see
  [ADR 0005](0005-deprecation-as-a-build-gate.md).

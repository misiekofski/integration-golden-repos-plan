# ADR 0002 — Entity identifiers and the pagination cursor

- **Status**: Accepted
- **Date**: 2026-10-01

## Context

Two decisions that look unrelated and are not: what an entity ID is, and what a
pagination cursor contains. The cursor has to name a stable sort position, and the
cheapest stable sort position is an identifier that already sorts.

## Decision

**IDs are UUIDv4 strings.** **The keyset cursor sorts on `(created_at, id)`**, with a
composite index on that pair in every table.

UUIDv7 would have been better: it sorts by creation time, so the cursor could carry a
single column and the index would be one key wide. Python 3.12's `uuid` module does
not implement it, and taking a third-party dependency for an ID generator, in a
template that three repos copy, is a worse trade than carrying a two-column sort key.

The cursor is **opaque and HMAC-signed**:

- *Opaque*, because the moment a cursor is legible a client parses it, and we can
  never change its contents again without breaking them.
- *Signed*, because an unsigned cursor is caller-controlled input that reaches the
  `WHERE` clause. A forged cursor lets a caller seek to an arbitrary key — at best a
  way to probe for the existence of rows, and in a service that later adds tenant
  scoping to the cursor, a horizontal access-control bypass.

## Consequences

- Rotating `CURSOR_SECRET` invalidates outstanding cursors; a client re-requests page
  one. Documented on the parameter, and the reason the secret lives in Key Vault
  rather than in the image.
- Every table pays for the `(created_at, id)` index. Not a consideration at any volume
  these services will see.
- The sort direction is carried *inside* the cursor and checked against the request, so
  a client cannot change the sort halfway through a walk and silently skip or repeat
  rows. `listOrders` returns 422 if they try.

## Revisit when

Python ships UUIDv7 in the standard library, or the service takes a dependency that
already provides it. The migration is then a new column and a backfill, not a
redesign — the cursor is opaque, so nothing outside the repository layer knows what it
sorts on.

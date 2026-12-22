"""Accept → Store → Enqueue. The HTTP function does as little as possible, so it rarely fails."""

from __future__ import annotations

import json

from tm_flow.direct import event_key

REQUIRED = ("taskId", "plantCode", "status", "revision")


def accept(event: dict[str, object], ctx: object) -> int:
    """Validate, keep the payload in Blob, enqueue a small message, answer 202."""
    missing = [name for name in REQUIRED if not event.get(name)]
    if missing:
        # Can never succeed: tell the caller now instead of retrying it five times.
        ctx.log("rejected", missing=missing)  # type: ignore[attr-defined]
        return 400
    key = event_key(event)
    blob = f"parsable/{key}.json"
    ctx.blob.put(blob, json.dumps(event).encode())  # type: ignore[attr-defined]
    ctx.queue.send({"key": key, "blob": blob, "attempt": 0})  # type: ignore[attr-defined]
    return 202


def accept_shipment_event(event: dict[str, object], ctx: object) -> int:
    """Ready-to-ship (from Parsable) and carrier bookings (from SAP via Solace): just enqueue."""
    ctx.queue.send(dict(event))  # type: ignore[attr-defined]
    return 202

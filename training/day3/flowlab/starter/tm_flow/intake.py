"""Accept → Store → Enqueue (Lab 8 Part B: you write accept)."""

from __future__ import annotations

import json  # noqa: F401 - you will need it

from tm_flow.direct import event_key  # noqa: F401 - you will need it


def accept(event: dict[str, object], ctx: object) -> int:
    """Parsable calls this. Make it small and boring so it almost never fails.

    Todo:
    1. Reject what can never succeed (missing taskId, plantCode, status, revision): return 400.
    2. Store the full payload in Blob (ctx.blob.put), name it after the business key.
    3. Enqueue a SMALL message: key, blob name, attempt 0 (ctx.queue.send).
    4. Return 202.
    """
    raise NotImplementedError("Lab 8 Part B: implement accept() in tm_flow/intake.py")


def accept_shipment_event(event: dict[str, object], ctx: object) -> int:
    """Ready-to-ship (from Parsable) and carrier bookings (from SAP via Solace): just enqueue."""
    ctx.queue.send(dict(event))  # type: ignore[attr-defined]
    return 202

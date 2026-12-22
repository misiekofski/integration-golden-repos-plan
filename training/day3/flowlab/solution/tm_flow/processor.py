"""Queue-triggered processor: dedupe on the business key, post to SAP, back off when SAP is down."""

from __future__ import annotations

import json

from flowlab_api import RetryLater, SapUnavailable

MAX_ATTEMPTS = 8  # 30 s, 1, 2, 4, 8, 15, 15, 15 min: covers a 1-hour SAP outage


def backoff(attempt: int) -> int:
    """Seconds to wait before the next attempt (exponential, capped at 15 min)."""
    return min(30 * 2**attempt, 900)


def process(message: dict[str, object], ctx: object) -> None:
    """Post one Parsable event to SAP exactly once (as far as we can tell)."""
    body = dict(message["body"])  # type: ignore[call-overload]
    key = str(body["key"])
    row = ctx.ledger.get(key)  # type: ignore[attr-defined]
    if row and row.get("status") == "posted":
        ctx.log("duplicate ignored", key=key)  # type: ignore[attr-defined]
        return
    event = json.loads(ctx.blob.get(str(body["blob"])))  # type: ignore[attr-defined]
    attempt = int(body.get("attempt", 0))
    try:
        doc = ctx.sap.post(  # type: ignore[attr-defined]
            {"key": key, "plant": event["plantCode"], "status": event["status"]}
        )
    except SapUnavailable:
        if attempt >= MAX_ATTEMPTS:
            raise  # let the queue retry a few times more, then poison: a human looks at it
        raise RetryLater(backoff(attempt), {**body, "attempt": attempt + 1}) from None
    ctx.ledger.update(key, status="posted", sap_doc=doc, at=ctx.now())  # type: ignore[attr-defined]

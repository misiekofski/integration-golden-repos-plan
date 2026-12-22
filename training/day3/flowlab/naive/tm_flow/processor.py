"""A first processor, as most people write it: no backoff, no idempotency (Lab 8 Part E)."""

from __future__ import annotations

import json


def process(message: dict[str, object], ctx: object) -> None:
    """Read the payload, post to SAP. Any exception: the queue retries, then poison."""
    body = dict(message["body"])  # type: ignore[call-overload]
    event = json.loads(ctx.blob.get(str(body["blob"])))  # type: ignore[attr-defined]
    ctx.sap.post({"key": body["key"], "plant": event["plantCode"], "status": event["status"]})  # type: ignore[attr-defined]

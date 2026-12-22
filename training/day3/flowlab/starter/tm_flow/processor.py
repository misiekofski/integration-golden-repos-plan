"""Queue-triggered processor (Lab 8 Parts B and C: you write process)."""

from __future__ import annotations

from flowlab_api import RetryLater, SapUnavailable  # noqa: F401 - you will need them


def process(message: dict[str, object], ctx: object) -> None:
    """Called for every queue message: {"body": {...what accept() sent...}, "dequeue_count": n}.

    Part B (first version):
    1. Read the payload from Blob (ctx.blob.get) using the name in the message.
    2. Post to SAP: ctx.sap.post({"key": key, "plant": ..., "status": ...}).
    3. Return normally = success (message deleted). Raise = the queue retries it.

    Part C (make it safe):
    4. Duplicates: Parsable can send the same event twice, the ops console can replay it.
       Look the key up in ctx.ledger first; record it as posted after SAP succeeds.
    5. Backoff: when SAP is down (SapUnavailable), raise RetryLater(seconds, new_body)
       with an attempt counter in the body, instead of letting the queue retry instantly.
    """
    raise NotImplementedError("Lab 8 Part B: implement process() in tm_flow/processor.py")

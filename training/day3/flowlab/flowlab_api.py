"""What your flow code may use (Lab 8). The simulator and the real Azure adapter provide it.

Your functions get a ``ctx`` with these ports:

    ctx.blob.put(name, data: bytes) / ctx.blob.get(name) -> bytes
    ctx.queue.send(body: dict, delay_s=0)                 # Storage Queue
    ctx.ledger.get(key) -> dict | None                     # Table Storage
    ctx.ledger.insert_if_absent(key, row) -> bool          # False if the key exists
    ctx.ledger.update(key, **fields)
    ctx.sap.post(doc: dict) -> str                         # via Solace; raises SapUnavailable
    ctx.parsable.update(key, **fields)                     # Parsable API
    ctx.now() -> int                                       # seconds
    ctx.log(message, **fields)

Exceptions you raise to tell the runtime what to do:

    raise RetryLater(seconds, new_body)   # re-enqueue with a delay (backoff you control)
    any other exception                   # the queue retries; after maxDequeueCount: poison
"""

from __future__ import annotations


class SapUnavailable(RuntimeError):
    """SAP (or Solace in front of it) is down or busy. Worth retrying later."""


class RetryLater(Exception):
    """Re-enqueue ``body`` so it becomes visible after ``seconds``."""

    def __init__(self, seconds: int, body: dict[str, object]) -> None:
        """Store the delay and the body to re-enqueue."""
        super().__init__(f"retry in {seconds}s")
        self.seconds = seconds
        self.body = body


class Invalid(ValueError):
    """The payload can never succeed. Reject it at the door (4xx), don't retry it."""

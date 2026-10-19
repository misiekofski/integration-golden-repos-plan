"""Asynchronous order exports and their completion webhook.

The job store is an in-process dict, which is honest for a template and wrong for
production -- see ``docs/adr/0004-async-exports.md``. What is *not* a simplification,
and is the part worth copying, is the delivery contract:

* The webhook body carries ``eventId``, ``eventType``, ``occurredAt`` and the
  correlation ID, so a receiver can deduplicate and join to our traces.
* It is signed with HMAC-SHA256 over ``{timestamp}.{body}`` and sent as
  ``X-Signature: t=<unix>,v1=<hex>``. The timestamp is inside the signed payload,
  which is what stops an attacker replaying yesterday's delivery.
* Retries are bounded, exponential, and jittered, and only retry what is worth
  retrying: 5xx, 429 and connection errors. A 400 means the receiver will never
  accept it, so retrying is just a slow denial of service against them.
* ``traceparent`` goes out on the request, so the receiver's trace joins ours. This
  is the same mechanism the ETL repo uses on blob metadata.
"""

from __future__ import annotations

import asyncio
import csv
import hashlib
import hmac
import io
import json
import secrets
import time
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx

from integration_platform.errors import ErrorCode
from integration_platform.observability import (
    get_correlation_id,
    get_logger,
    inject_context,
)
from orders_api.domain.models import Order
from orders_api.schemas.v1 import ExportRead

log = get_logger(__name__)

RETRYABLE_STATUS = frozenset({408, 425, 429, 500, 502, 503, 504})


@dataclass
class ExportJob:
    """One export request and its outcome."""

    id: str
    order_id: str
    export_format: str
    status: str = "PENDING"
    requested_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    completed_at: datetime | None = None
    result_url: str | None = None
    error_code: ErrorCode | None = None
    correlation_id: str | None = None
    payload: str | None = None

    def to_schema(self) -> ExportRead:
        """Project onto the wire model."""
        return ExportRead(
            id=self.id,
            order_id=self.order_id,
            status=self.status,
            format=self.export_format,
            requested_at=self.requested_at,
            completed_at=self.completed_at,
            result_url=self.result_url,
            error_code=self.error_code.value if self.error_code else None,
        )


@dataclass
class WebhookSubscription:
    """A registered webhook endpoint and its signing secret."""

    id: str
    url: str
    events: tuple[str, ...]
    secret: str
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def sign_payload(secret: str, body: bytes, timestamp: int) -> str:
    """Return the ``X-Signature`` header value for ``body``.

    Signing ``{timestamp}.{body}`` rather than ``body`` alone is what makes the
    signature non-replayable: a receiver rejects anything whose timestamp is more
    than a few minutes old, and the attacker cannot move the timestamp without
    invalidating the MAC.
    """
    signed = f"{timestamp}.".encode() + body
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


def verify_signature(
    secret: str, body: bytes, header: str, *, tolerance_seconds: int = 300
) -> bool:
    """Verify a signature header. Shipped so receivers have a reference implementation.

    ``tests/unit/test_webhooks.py`` round-trips this against :func:`sign_payload`,
    and the lab hands participants a deliberately-broken copy to find.
    """
    try:
        parts = dict(item.split("=", 1) for item in header.split(","))
        timestamp = int(parts["t"])
        provided = parts["v1"]
    except (ValueError, KeyError):
        return False
    if abs(int(time.time()) - timestamp) > tolerance_seconds:
        return False
    expected = sign_payload(secret, body, timestamp).split("v1=", 1)[1]
    return hmac.compare_digest(expected, provided)


def _render_csv(order: Order) -> str:
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["orderId", "status", "currency", "sku", "quantity", "unitPrice", "lineTotal"])
    for line in order.lines:
        writer.writerow(
            [
                order.id,
                order.status.value,
                order.currency,
                line.sku,
                line.quantity,
                f"{line.unit_price:.2f}",
                f"{line.line_total:.2f}",
            ]
        )
    return buffer.getvalue()


def _render_json(order: Order) -> str:
    def encode(value: Any) -> str:
        if isinstance(value, Decimal):
            return f"{value:.2f}"
        if isinstance(value, datetime):
            return value.isoformat()
        raise TypeError(f"Unserialisable value of type {type(value).__name__}")

    return json.dumps(
        {
            "orderId": order.id,
            "customerId": order.customer_id,
            "status": order.status.value,
            "currency": order.currency,
            "total": order.total,
            "lines": [
                {
                    "sku": line.sku,
                    "quantity": line.quantity,
                    "unitPrice": line.unit_price,
                    "lineTotal": line.line_total,
                }
                for line in order.lines
            ],
        },
        default=encode,
        indent=2,
    )


class ExportService:
    """Accepts export jobs, runs them, and notifies subscribers."""

    def __init__(
        self,
        *,
        timeout_seconds: float = 5.0,
        max_attempts: int = 5,
        client_factory: Any = None,
    ) -> None:
        """Build the service. ``client_factory`` is injected by the webhook tests."""
        self._jobs: dict[str, ExportJob] = {}
        self._subscriptions: dict[str, WebhookSubscription] = {}
        self._timeout = timeout_seconds
        self._max_attempts = max_attempts
        self._client_factory = client_factory or (lambda: httpx.AsyncClient(timeout=self._timeout))

    # --- jobs -----------------------------------------------------------

    def accept(self, *, order_id: str, export_format: str) -> ExportJob:
        """Record an accepted job and return it, before any work happens."""
        job = ExportJob(
            id=str(uuid.uuid4()),
            order_id=order_id,
            export_format=export_format,
            correlation_id=get_correlation_id(),
        )
        self._jobs[job.id] = job
        return job

    def get(self, job_id: str) -> ExportJob | None:
        """Return a job by ID."""
        return self._jobs.get(job_id)

    async def run(self, *, job_id: str, order: Order, callback_url: str | None = None) -> None:
        """Produce the export and notify, never raising into the caller.

        A background task that raises takes its traceback nowhere useful, so every
        failure is caught, recorded on the job and logged with the correlation ID of
        the request that started it.
        """
        job = self._jobs[job_id]
        job.status = "RUNNING"
        try:
            job.payload = _render_csv(order) if job.export_format == "csv" else _render_json(order)
            job.status = "SUCCEEDED"
            job.completed_at = datetime.now(UTC)
            job.result_url = f"/v1/orders/{order.id}/exports/{job.id}/content"
            log.info("export_succeeded", export_id=job.id, order_id=order.id)
        except Exception as exc:
            job.status = "FAILED"
            job.completed_at = datetime.now(UTC)
            job.error_code = ErrorCode.INTERNAL_ERROR
            log.error("export_failed", export_id=job.id, order_id=order.id, exc_info=exc)

        await self.notify(
            event_type="order.exported",
            data=job.to_schema().model_dump(by_alias=True, mode="json"),
            explicit_url=callback_url,
        )

    # --- webhooks -------------------------------------------------------

    def subscribe(self, *, url: str, events: list[str]) -> WebhookSubscription:
        """Register an endpoint and mint its signing secret."""
        subscription = WebhookSubscription(
            id=str(uuid.uuid4()),
            url=url,
            events=tuple(events),
            secret=secrets.token_urlsafe(32),
        )
        self._subscriptions[subscription.id] = subscription
        return subscription

    def subscriptions(self) -> list[WebhookSubscription]:
        """Return every registered subscription."""
        return list(self._subscriptions.values())

    def unsubscribe(self, subscription_id: str) -> bool:
        """Remove a subscription, returning whether it existed."""
        return self._subscriptions.pop(subscription_id, None) is not None

    async def notify(
        self, *, event_type: str, data: dict[str, Any], explicit_url: str | None = None
    ) -> None:
        """Deliver ``event_type`` to every interested subscriber."""
        targets = [
            (subscription.url, subscription.secret)
            for subscription in self._subscriptions.values()
            if event_type in subscription.events
        ]
        if explicit_url:
            targets.append((explicit_url, ""))
        if not targets:
            return

        envelope = {
            "eventId": str(uuid.uuid4()),
            "eventType": event_type,
            "occurredAt": datetime.now(UTC).isoformat(),
            "correlationId": get_correlation_id(),
            "data": data,
        }
        body = json.dumps(envelope, separators=(",", ":")).encode("utf-8")
        await asyncio.gather(
            *(self._deliver(url, secret, body, event_type) for url, secret in targets),
            return_exceptions=True,
        )

    async def _deliver(self, url: str, secret: str, body: bytes, event_type: str) -> None:
        """POST ``body`` to ``url`` with bounded, jittered retries."""
        headers = {
            "content-type": "application/json",
            "user-agent": "orders-api-webhook/1",
            "x-event-type": event_type,
        }
        if secret:
            headers["x-signature"] = sign_payload(secret, body, int(time.time()))
        inject_context(headers)

        async with self._client_factory() as client:
            for attempt in range(1, self._max_attempts + 1):
                try:
                    response = await client.post(url, content=body, headers=headers)
                    if response.status_code < 400:
                        log.info("webhook_delivered", url=url, attempt=attempt)
                        return
                    if response.status_code not in RETRYABLE_STATUS:
                        # The receiver rejected it on the merits. Retrying is just
                        # a slow denial of service against them.
                        log.warning(
                            "webhook_rejected",
                            url=url,
                            status=response.status_code,
                            attempt=attempt,
                        )
                        return
                    log.warning(
                        "webhook_retrying", url=url, status=response.status_code, attempt=attempt
                    )
                except httpx.HTTPError as exc:
                    log.warning("webhook_transport_error", url=url, attempt=attempt, error=str(exc))

                if attempt < self._max_attempts:
                    # Exponential with jitter: a shared outage must not produce a
                    # synchronised retry stampede when the receiver comes back.
                    backoff = min(2.0**attempt, 30.0) * (0.5 + secrets.randbelow(100) / 200)
                    await asyncio.sleep(backoff)

        log.error("webhook_delivery_exhausted", url=url, attempts=self._max_attempts)


_SERVICE: ExportService | None = None


def get_export_service() -> ExportService:
    """Return the process-wide export service."""
    global _SERVICE
    if _SERVICE is None:
        _SERVICE = ExportService()
    return _SERVICE


def set_export_service(service: ExportService | None) -> None:
    """Replace the process-wide service. Called by the app factory and by tests."""
    global _SERVICE
    _SERVICE = service

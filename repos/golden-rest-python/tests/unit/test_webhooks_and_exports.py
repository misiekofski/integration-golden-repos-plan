"""The asynchronous-callback pattern: 202, status polling, signed delivery, retry.

Module 1's synchronous-versus-asynchronous discussion runs against this code, so
the tests here are also the worked examples. They use a fake transport rather than
a real server: delivery semantics (what is signed, what is retried, what is not)
are the subject, and a socket adds nothing to that.
"""

from __future__ import annotations

import json
import time

import httpx
import pytest

from integration_platform.observability import (
    configure_tracing,
    correlation_context,
    get_tracer,
)
from orders_api.exports import ExportService, sign_payload, verify_signature


class RecordingTransport(httpx.AsyncBaseTransport):
    """Returns a scripted sequence of statuses and records every attempt."""

    def __init__(self, statuses: list[int | type[Exception]]) -> None:
        self.statuses = list(statuses)
        self.requests: list[httpx.Request] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        outcome = self.statuses.pop(0) if self.statuses else 200
        if isinstance(outcome, type) and issubclass(outcome, Exception):
            raise httpx.ConnectError("refused", request=request)
        return httpx.Response(outcome, request=request)


def service_with(transport: RecordingTransport, *, max_attempts: int = 3) -> ExportService:
    return ExportService(
        timeout_seconds=1.0,
        max_attempts=max_attempts,
        client_factory=lambda: httpx.AsyncClient(transport=transport, timeout=1.0),
    )


class TestSignature:
    def test_round_trips(self):
        body = b'{"eventType":"order.exported"}'
        header = sign_payload("secret", body, int(time.time()))
        assert verify_signature("secret", body, header)

    def test_rejects_a_modified_body(self):
        header = sign_payload("secret", b"original", int(time.time()))
        assert not verify_signature("secret", b"tampered", header)

    def test_rejects_the_wrong_secret(self):
        header = sign_payload("secret", b"body", int(time.time()))
        assert not verify_signature("other-secret", b"body", header)

    def test_rejects_a_replayed_delivery(self):
        """The timestamp is inside the signed payload precisely so this fails."""
        stale = sign_payload("secret", b"body", int(time.time()) - 3600)
        assert not verify_signature("secret", b"body", stale)

    @pytest.mark.parametrize("header", ["", "garbage", "t=notanumber,v1=x", "v1=onlysig"])
    def test_rejects_malformed_headers(self, header):
        assert not verify_signature("secret", b"body", header)


class TestDelivery:
    async def test_successful_delivery_is_signed(self):
        transport = RecordingTransport([200])
        service = service_with(transport)
        subscription = service.subscribe(url="https://example.com/hook", events=["order.exported"])

        await service.notify(event_type="order.exported", data={"id": "x"})

        assert len(transport.requests) == 1
        request = transport.requests[0]
        assert verify_signature(
            subscription.secret, request.content, request.headers["x-signature"]
        )

    async def test_delivery_propagates_the_trace_and_the_correlation_id(self):
        """The receiver's trace joins ours -- the same mechanism the ETL repo uses
        on blob metadata, and the thing that makes the Day 3 demo land.

        Note what is *not* asserted: a delivery made outside any span carries no
        ``traceparent``, because there is no trace to continue. Fabricating one
        there would produce a trace with no parent and no meaning.
        """
        configure_tracing(service="test", env="local")
        transport = RecordingTransport([200])
        service = service_with(transport)
        service.subscribe(url="https://example.com/hook", events=["order.exported"])

        with correlation_context("corr-abc-123"), get_tracer(__name__).start_as_current_span("t"):
            await service.notify(event_type="order.exported", data={"id": "x"})

        headers = transport.requests[0].headers
        assert "traceparent" in headers
        assert headers["x-correlation-id"] == "corr-abc-123"
        assert json.loads(transport.requests[0].content)["correlationId"] == "corr-abc-123"

    async def test_envelope_carries_what_a_receiver_needs_to_deduplicate(self):
        transport = RecordingTransport([200])
        service = service_with(transport)
        service.subscribe(url="https://example.com/hook", events=["order.exported"])

        await service.notify(event_type="order.exported", data={"id": "x"})

        envelope = json.loads(transport.requests[0].content)
        assert set(envelope) >= {"eventId", "eventType", "occurredAt", "correlationId", "data"}

    async def test_retries_a_server_error_then_succeeds(self):
        transport = RecordingTransport([503, 200])
        service = service_with(transport)
        service.subscribe(url="https://example.com/hook", events=["order.exported"])

        await service.notify(event_type="order.exported", data={})

        assert len(transport.requests) == 2

    async def test_does_not_retry_a_client_error(self):
        """A 400 means the receiver will never accept it. Retrying is a slow DoS."""
        transport = RecordingTransport([400, 200])
        service = service_with(transport)
        service.subscribe(url="https://example.com/hook", events=["order.exported"])

        await service.notify(event_type="order.exported", data={})

        assert len(transport.requests) == 1

    async def test_retries_are_bounded(self):
        transport = RecordingTransport([503, 503, 503, 503, 503])
        service = service_with(transport, max_attempts=3)
        service.subscribe(url="https://example.com/hook", events=["order.exported"])

        await service.notify(event_type="order.exported", data={})

        assert len(transport.requests) == 3

    async def test_only_subscribers_to_the_event_are_notified(self):
        transport = RecordingTransport([200, 200])
        service = service_with(transport)
        service.subscribe(url="https://example.com/exported", events=["order.exported"])
        service.subscribe(url="https://example.com/placed", events=["order.placed"])

        await service.notify(event_type="order.exported", data={})

        assert len(transport.requests) == 1
        assert str(transport.requests[0].url) == "https://example.com/exported"

    async def test_one_failing_subscriber_does_not_block_another(self):
        transport = RecordingTransport([Exception, 200, 200])
        service = service_with(transport, max_attempts=1)
        service.subscribe(url="https://example.com/a", events=["order.exported"])
        service.subscribe(url="https://example.com/b", events=["order.exported"])

        await service.notify(event_type="order.exported", data={})

        assert len(transport.requests) == 2


class TestExportEndpoint:
    async def test_accepts_with_202_and_a_status_location(self, client, seeded):
        order = await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
        order_id = order.json()["id"]

        response = await client.post(f"/v1/orders/{order_id}/exports", json={"format": "csv"})

        assert response.status_code == 202
        assert "/exports/" in response.headers["location"]
        assert response.headers["retry-after"] == "2"
        assert response.json()["status"] in {"PENDING", "RUNNING", "SUCCEEDED"}

    async def test_status_resource_reports_completion(self, client, seeded):
        order = await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
        order_id = order.json()["id"]
        await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 2},
        )
        accepted = await client.post(f"/v1/orders/{order_id}/exports", json={"format": "json"})
        export_id = accepted.json()["id"]

        status = await client.get(f"/v1/orders/{order_id}/exports/{export_id}")

        assert status.status_code == 200
        assert status.json()["status"] == "SUCCEEDED"
        assert status.json()["resultUrl"]

    async def test_export_for_another_order_is_not_found(self, client, seeded):
        """Addressing a job under the wrong parent must not leak its existence."""
        first = (await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})).json()
        second = (
            await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
        ).json()
        export_id = (
            await client.post(f"/v1/orders/{first['id']}/exports", json={"format": "csv"})
        ).json()["id"]

        response = await client.get(f"/v1/orders/{second['id']}/exports/{export_id}")

        assert response.status_code == 404

    async def test_plain_http_callback_is_rejected(self, client, seeded):
        order = (await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})).json()
        response = await client.post(
            f"/v1/orders/{order['id']}/exports",
            json={"format": "csv", "callbackUrl": "http://attacker.example/collect"},
        )
        assert response.status_code == 422


class TestWebhookRegistration:
    async def test_secret_is_returned_once_and_never_again(self, client):
        created = await client.post(
            "/v1/webhooks",
            json={"url": "https://example.com/hook", "events": ["order.placed"]},
        )
        assert created.status_code == 201
        assert created.json()["secret"]

        listed = await client.get("/v1/webhooks")
        assert all(item["secret"] is None for item in listed.json())

    async def test_unknown_event_names_the_supported_ones(self, client):
        response = await client.post(
            "/v1/webhooks", json={"url": "https://example.com/h", "events": ["order.exploded"]}
        )
        assert response.status_code == 422
        assert "order.placed" in response.json()["detail"]

    async def test_delete_removes_the_subscription(self, client):
        created = await client.post(
            "/v1/webhooks", json={"url": "https://example.com/h", "events": ["order.placed"]}
        )
        webhook_id = created.json()["id"]

        assert (await client.delete(f"/v1/webhooks/{webhook_id}")).status_code == 204
        assert (await client.delete(f"/v1/webhooks/{webhook_id}")).status_code == 404

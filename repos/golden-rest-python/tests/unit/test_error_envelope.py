"""Doc 02: "a test asserts that every 4xx/5xx has `content-type:
application/problem+json` and a `code`".

This is that test. It is the one that stops a future contributor from reaching for
``HTTPException(404)`` and quietly introducing a second error shape.
"""

from __future__ import annotations

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient

from integration_platform.errors import PROBLEM_CONTENT_TYPE, ErrorCode
from integration_platform.observability import sanitise_correlation_id
from orders_api.config import local_settings
from orders_api.main import create_app


async def _every_failing_request(client: AsyncClient, seeded: dict[str, str]):
    """Produce one request per failure mode the app can reach."""
    order = await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
    order_id = order.json()["id"]
    return [
        ("unrouted path", await client.get("/v1/nope")),
        ("wrong method", await client.delete("/v1/customers")),
        ("unknown customer", await client.get("/v1/customers/missing")),
        ("unknown order", await client.get("/v1/orders/missing")),
        ("unknown product", await client.get("/v1/products/missing")),
        (
            "body validation",
            await client.post("/v1/customers", json={"email": "not-an-email"}),
        ),
        (
            "query validation",
            await client.get("/v1/orders", params={"limit": 0}),
        ),
        (
            "bad cursor",
            await client.get("/v1/orders", params={"cursor": "v1.forged.signature"}),
        ),
        (
            "cursor and offset together",
            await client.get("/v1/orders", params={"cursor": "x", "offset": 1}),
        ),
        (
            "illegal transition",
            await client.put(f"/v1/orders/{order_id}/status", json={"status": "FULFILLED"}),
        ),
        (
            "unknown product on a line",
            await client.post(
                f"/v1/orders/{order_id}/lines", json={"productId": "x", "quantity": 1}
            ),
        ),
        (
            "plain-http webhook",
            await client.post(
                "/v1/webhooks", json={"url": "http://example.com/hook", "events": ["order.placed"]}
            ),
        ),
        (
            "unknown event type",
            await client.post(
                "/v1/webhooks", json={"url": "https://example.com/h", "events": ["nope"]}
            ),
        ),
    ]


class TestEveryErrorIsAProblem:
    async def test_all_failures_use_the_problem_envelope(self, client, seeded):
        results = await _every_failing_request(client, seeded)
        assert results, "no failing requests were produced"

        for label, response in results:
            assert response.status_code >= 400, f"{label} did not fail"
            assert response.headers["content-type"].startswith(PROBLEM_CONTENT_TYPE), (
                f"{label} returned {response.headers['content-type']!r}"
            )
            body = response.json()
            for member in ("type", "title", "status", "code"):
                assert member in body, f"{label} response has no {member!r}"
            assert body["code"] in {code.value for code in ErrorCode}, (
                f"{label} returned an unknown code {body['code']!r}"
            )
            assert body["status"] == response.status_code, f"{label} status disagrees with body"

    async def test_correlation_id_is_on_the_body_and_the_header(self, client):
        response = await client.get("/v1/customers/missing")
        assert response.status_code == 404
        assert response.headers["x-correlation-id"]
        assert response.json()["correlationId"] == response.headers["x-correlation-id"]

    async def test_caller_supplied_correlation_id_is_echoed(self, client):
        response = await client.get(
            "/v1/customers/missing", headers={"X-Correlation-Id": "trace-me-123"}
        )
        assert response.headers["x-correlation-id"] == "trace-me-123"

    @pytest.mark.parametrize(
        "hostile",
        [
            "a" * 200,  # unbounded growth in every log line
            "has spaces",  # not in the documented alphabet
            "<script>alert(1)</script>",  # reflected into a log viewer
            chr(10).join(["abc", "X-Injected: yes"]),  # header splitting
            chr(0).join(["abc", "def"]),  # NUL
        ],
    )
    def test_hostile_correlation_ids_are_rejected_not_reflected(self, hostile):
        """An inbound header reaches every log line and the response. Validate it.

        Asserted against the sanitiser directly rather than over HTTP, because
        httpx refuses to *send* some of these -- and the point is that the service
        must not trust a client that is less fastidious.
        """
        assert sanitise_correlation_id(hostile) is None

    @pytest.mark.parametrize("acceptable", ["abc-123", "trace.id:1", "A_b-c.d:e", "x" * 128])
    def test_well_formed_correlation_ids_are_kept(self, acceptable):
        assert sanitise_correlation_id(acceptable) == acceptable

    async def test_validation_failure_names_the_field(self, client):
        response = await client.post("/v1/customers", json={"email": "x", "displayName": ""})
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == ErrorCode.VALIDATION_FAILED.value
        fields = {violation["field"] for violation in body["violations"]}
        assert "email" in fields

    async def test_unexpected_exception_returns_no_internal_detail(self):
        """A bug must produce a correlation ID and nothing else."""
        app: FastAPI = create_app(local_settings(cursor_secret="test-secret-0123456789"))

        @app.get("/boom")
        async def boom() -> None:
            raise RuntimeError("connection string postgres://user:hunter2@db/prod")

        async with app.router.lifespan_context(app):
            transport = ASGITransport(app=app, raise_app_exceptions=False)
            async with AsyncClient(transport=transport, base_url="http://test") as http:
                response = await http.get("/boom")

        assert response.status_code == 500
        body = response.json()
        assert body["code"] == ErrorCode.INTERNAL_ERROR.value
        assert "detail" not in body
        assert "hunter2" not in response.text
        assert body["correlationId"]


class TestProblemSchemaIsInTheContract:
    def test_problem_is_referenced_by_documented_error_responses(self, app):
        spec = app.openapi()
        assert "Problem" in spec["components"]["schemas"]
        get_customer = spec["paths"]["/v1/customers/{customer_id}"]["get"]
        ref = get_customer["responses"]["404"]["content"][PROBLEM_CONTENT_TYPE]["schema"]["$ref"]
        assert ref == "#/components/schemas/Problem"

    def test_every_error_code_is_enumerated_in_the_contract(self, app):
        spec = app.openapi()
        documented = set(spec["components"]["schemas"]["Problem"]["properties"]["code"]["enum"])
        assert documented == {code.value for code in ErrorCode}


@pytest.mark.parametrize("path", ["/v1/customers", "/v1/orders", "/v1/products"])
def test_every_collection_operation_documents_its_errors(app, path):
    operation = app.openapi()["paths"][path]["get"]
    for status in ("400", "401", "403", "500"):
        assert status in operation["responses"], f"{path} does not document {status}"

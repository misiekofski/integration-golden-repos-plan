"""The HTTP surface: happy paths, filters, versioning, and the response conventions.

These run against the real routers with in-memory repositories, so they are fast
enough to run on every save and still exercise routing, validation, serialisation
and the error envelope.
"""

from __future__ import annotations

import pytest


class TestCustomers:
    async def test_create_returns_201_with_location_and_etag(self, client):
        response = await client.post(
            "/v1/customers", json={"email": "ada@example.com", "displayName": "Ada"}
        )
        assert response.status_code == 201
        assert response.headers["location"].endswith(f"/v1/customers/{response.json()['id']}")
        assert response.headers["etag"] == '"1"'

    async def test_duplicate_email_is_a_conflict(self, client):
        body = {"email": "ada@example.com", "displayName": "Ada"}
        assert (await client.post("/v1/customers", json=body)).status_code == 201
        conflict = await client.post("/v1/customers", json=body)
        assert conflict.status_code == 409
        assert conflict.json()["code"] == "CONFLICT"

    async def test_unknown_field_is_rejected_rather_than_ignored(self, client):
        """`extra="forbid"`: a typo'd field name must not be silently dropped."""
        response = await client.post(
            "/v1/customers",
            json={"email": "a@example.com", "displayName": "A", "dispalyName": "typo"},
        )
        assert response.status_code == 422

    async def test_stale_if_match_is_rejected(self, client, seeded):
        customer_id = seeded["customer_id"]
        await client.patch(f"/v1/customers/{customer_id}", json={"displayName": "Once"})

        stale = await client.patch(
            f"/v1/customers/{customer_id}",
            json={"displayName": "Twice"},
            headers={"If-Match": '"1"'},
        )

        assert stale.status_code == 412
        assert stale.json()["code"] == "PRECONDITION_FAILED"


class TestProducts:
    async def test_money_is_serialised_as_a_string(self, client, seeded):
        """A float here would eventually lose a cent. The contract says string."""
        product = (await client.get(f"/v1/products/{seeded['product_id']}")).json()
        assert product["unitPrice"] == "19.99"
        assert isinstance(product["unitPrice"], str)

    async def test_deactivate_is_a_soft_delete(self, client, seeded):
        product_id = seeded["product_id"]
        assert (await client.delete(f"/v1/products/{product_id}")).status_code == 204

        after = await client.get(f"/v1/products/{product_id}")
        assert after.status_code == 200
        assert after.json()["active"] is False

    async def test_active_filter(self, client, seeded):
        await client.post("/v1/products", json={"sku": "gone", "name": "Gone", "unitPrice": "1.00"})
        await client.delete(f"/v1/products/{seeded['product_id']}")

        active = (await client.get("/v1/products", params={"active": True})).json()
        assert {item["sku"] for item in active["items"]} == {"GONE"}

    async def test_duplicate_sku_is_a_conflict(self, client, seeded):
        response = await client.post(
            "/v1/products", json={"sku": "WIDGET-1", "name": "Dup", "unitPrice": "1.00"}
        )
        assert response.status_code == 409


class TestOrders:
    @pytest.fixture
    async def order_id(self, client, seeded) -> str:
        response = await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
        return response.json()["id"]

    async def test_unknown_customer_is_a_422_not_a_500(self, client):
        response = await client.post("/v1/orders", json={"customerId": "nope"})
        assert response.status_code == 422

    async def test_adding_lines_recomputes_the_total(self, client, seeded, order_id):
        await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 2},
        )
        order = (
            await client.post(
                f"/v1/orders/{order_id}/lines",
                json={"productId": seeded["product_id"], "quantity": 1},
            )
        ).json()

        assert len(order["lines"]) == 1
        assert order["lines"][0]["quantity"] == 3
        assert order["total"] == "59.97"

    async def test_lifecycle(self, client, seeded, order_id):
        await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 1},
        )
        placed = await client.put(f"/v1/orders/{order_id}/status", json={"status": "PLACED"})
        assert placed.status_code == 200
        assert placed.json()["placedAt"]

        illegal = await client.put(f"/v1/orders/{order_id}/status", json={"status": "DRAFT"})
        assert illegal.status_code == 409
        assert "PLACED" in illegal.json()["detail"]

    async def test_placed_order_rejects_new_lines(self, client, seeded, order_id):
        await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 1},
        )
        await client.put(f"/v1/orders/{order_id}/status", json={"status": "PLACED"})

        response = await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 1},
        )
        assert response.status_code == 409

    async def test_status_filter(self, client, seeded, order_id):
        await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 1},
        )
        await client.put(f"/v1/orders/{order_id}/status", json={"status": "PLACED"})
        await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})

        placed = (await client.get("/v1/orders", params={"status": "PLACED"})).json()
        assert [item["id"] for item in placed["items"]] == [order_id]

    async def test_customer_filter(self, client, seeded, order_id):
        other = (
            await client.post(
                "/v1/customers", json={"email": "bob@example.com", "displayName": "Bob"}
            )
        ).json()
        await client.post("/v1/orders", json={"customerId": other["id"]})

        mine = (await client.get("/v1/orders", params={"customerId": seeded["customer_id"]})).json()
        assert [item["id"] for item in mine["items"]] == [order_id]

    async def test_contradictory_date_range_is_rejected(self, client):
        response = await client.get(
            "/v1/orders",
            params={
                "createdAfter": "2026-02-01T00:00:00Z",
                "createdBefore": "2026-01-01T00:00:00Z",
            },
        )
        assert response.status_code == 422
        assert "earlier than" in response.json()["detail"]

    async def test_descending_sort_reverses_the_page(self, client, seeded):
        ids = [
            (await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})).json()[
                "id"
            ]
            for _ in range(3)
        ]
        descending = (await client.get("/v1/orders", params={"sort": "-createdAt"})).json()
        assert [item["id"] for item in descending["items"]] == list(reversed(ids))

    async def test_unknown_filter_is_ignored_not_honoured(self, client, seeded, order_id):
        """There is no filter grammar: an unrecognised parameter does nothing."""
        response = await client.get("/v1/orders", params={"customerName": "Ada"})
        assert response.status_code == 200
        assert len(response.json()["items"]) == 1


class TestVersioning:
    async def test_v1_and_v2_serve_the_same_order_differently(self, client, seeded):
        order_id = (
            await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
        ).json()["id"]
        await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 1},
        )

        v1 = (await client.get(f"/v1/orders/{order_id}")).json()
        v2 = (await client.get(f"/v2/orders/{order_id}")).json()

        assert v1["total"] == "19.99"
        assert "total" not in v2
        assert v2["totals"]["gross"] == "19.99"

    async def test_v2_totals_add_up(self, client, seeded):
        order_id = (
            await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
        ).json()["id"]
        await client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": seeded["product_id"], "quantity": 3},
        )

        totals = (await client.get(f"/v2/orders/{order_id}")).json()["totals"]

        assert float(totals["net"]) + float(totals["tax"]) == pytest.approx(float(totals["gross"]))

    def test_v2_paths_are_additions_so_oasdiff_sees_no_break(self, app):
        """Shipping v2 must not trip the breaking-change gate. Changing v1 would."""
        paths = app.openapi()["paths"]
        assert "/v1/orders/{order_id}" in paths
        assert "/v2/orders/{order_id}" in paths


class TestOperationalEndpoints:
    async def test_health_does_not_require_auth_or_a_database(self, client):
        response = await client.get("/health")
        assert response.status_code == 200
        assert response.json()["status"] == "ok"

    async def test_health_is_not_in_the_contract(self, app):
        assert "/health" not in app.openapi()["paths"]


class TestMethodHandling:
    """RFC 9110 section 10.2.1. Found by the contract suite, not by hand -- see
    ``src/orders_api/api/methods.py`` for why FastAPI gets this wrong by default."""

    async def test_options_lists_every_method_on_the_resource(self, client):
        response = await client.request("OPTIONS", "/v1/customers")
        assert response.status_code == 204
        assert set(response.headers["allow"].split(", ")) == {"GET", "HEAD", "OPTIONS", "POST"}

    async def test_405_allow_is_the_union_not_one_route(self, client):
        """The default would say `Allow: GET` on a path that also accepts POST."""
        response = await client.delete("/v1/customers")
        assert response.status_code == 405
        assert set(response.headers["allow"].split(", ")) == {"GET", "HEAD", "OPTIONS", "POST"}

    async def test_item_paths_report_their_own_methods(self, client, seeded):
        response = await client.request("OPTIONS", f"/v1/customers/{seeded['customer_id']}")
        assert set(response.headers["allow"].split(", ")) == {"GET", "HEAD", "OPTIONS", "PATCH"}

    async def test_options_on_an_unrouted_path_is_404_not_204(self, client):
        """A 204 would confirm to a scanner that the path exists."""
        response = await client.request("OPTIONS", "/v1/nothing-here")
        assert response.status_code == 404

    async def test_405_body_is_still_a_problem_document(self, client):
        response = await client.delete("/v1/customers")
        assert response.headers["content-type"].startswith("application/problem+json")
        assert response.json()["code"]

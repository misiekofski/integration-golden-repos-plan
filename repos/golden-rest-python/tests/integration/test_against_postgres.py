"""The same behaviour, against real Postgres.

These are deliberately near-duplicates of assertions in ``tests/unit``. The
duplication is the mechanism: it is what proves the in-memory repositories are a
faithful double, and it is what catches the things only a real database has --
unique indexes, row-value comparison in the keyset query, transaction rollback,
``NUMERIC`` rounding.

If one of these fails and its unit twin passes, the in-memory implementation is
lying and that is the bug, not the test.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from integration_platform.errors import Conflict, PreconditionFailed
from orders_api.domain.models import Customer, Order, Product
from orders_api.repositories.sql import (
    SqlCustomerRepository,
    SqlOrderRepository,
    SqlProductRepository,
)

pytestmark = pytest.mark.integration


class TestThroughTheApi:
    async def test_full_order_lifecycle(self, pg_client):
        customer = await pg_client.post(
            "/v1/customers", json={"email": "ada@example.com", "displayName": "Ada"}
        )
        assert customer.status_code == 201

        product = await pg_client.post(
            "/v1/products", json={"sku": "widget-1", "name": "Widget", "unitPrice": "19.99"}
        )
        assert product.status_code == 201

        order = await pg_client.post("/v1/orders", json={"customerId": customer.json()["id"]})
        order_id = order.json()["id"]

        with_line = await pg_client.post(
            f"/v1/orders/{order_id}/lines",
            json={"productId": product.json()["id"], "quantity": 3},
        )
        assert with_line.json()["total"] == "59.97"

        placed = await pg_client.put(f"/v1/orders/{order_id}/status", json={"status": "PLACED"})
        assert placed.status_code == 200
        assert placed.json()["status"] == "PLACED"

        # Round-trips through the database, not a dict that happened to survive.
        reread = await pg_client.get(f"/v1/orders/{order_id}")
        assert reread.json()["total"] == "59.97"
        assert reread.json()["lines"][0]["unitPrice"] == "19.99"

    async def test_unique_email_is_enforced_by_the_database(self, pg_client):
        """The index, not a prior SELECT: that is the only part that is atomic."""
        body = {"email": "dup@example.com", "displayName": "Dup"}
        assert (await pg_client.post("/v1/customers", json=body)).status_code == 201
        assert (await pg_client.post("/v1/customers", json=body)).status_code == 409

    async def test_foreign_key_prevents_an_orphan_order(self, pg_client):
        response = await pg_client.post("/v1/orders", json={"customerId": "does-not-exist"})
        assert response.status_code == 422

    async def test_keyset_pagination_walks_every_row_once(self, pg_client):
        """Row-value comparison against the composite index, for real this time."""
        for index in range(25):
            await pg_client.post(
                "/v1/customers",
                json={"email": f"u{index}@example.com", "displayName": f"U{index}"},
            )

        seen: list[str] = []
        cursor: str | None = None
        for _ in range(20):
            params = {"limit": 7} | ({"cursor": cursor} if cursor else {})
            page = (await pg_client.get("/v1/customers", params=params)).json()
            seen.extend(item["id"] for item in page["items"])
            cursor = page["pageInfo"].get("nextCursor")
            if not cursor:
                break

        assert len(seen) == 25
        assert len(set(seen)) == 25

    async def test_money_survives_the_round_trip_exactly(self, pg_client):
        """NUMERIC(12,2), not FLOAT. A float loses this value."""
        created = await pg_client.post(
            "/v1/products", json={"sku": "precise", "name": "P", "unitPrice": "0.07"}
        )
        fetched = await pg_client.get(f"/v1/products/{created.json()['id']}")
        assert fetched.json()["unitPrice"] == "0.07"

    async def test_failed_request_rolls_back_its_writes(self, pg_client):
        """One transaction per request: a handler that raises leaves no trace."""
        before = (await pg_client.get("/v1/orders")).json()["items"]
        await pg_client.post("/v1/orders", json={"customerId": "nope"})
        after = (await pg_client.get("/v1/orders")).json()["items"]
        assert len(before) == len(after)


class TestRepositoriesDirectly:
    async def test_optimistic_lock_rejects_a_stale_write(self, pg_session_factory):
        async with pg_session_factory() as session:
            repo = SqlCustomerRepository(session)
            stored = await repo.add(Customer.create(email="lock@example.com", display_name="L"))
            await session.commit()

            first = stored.rename("First")
            await repo.update(first)
            await session.commit()

            # A second writer who read version 1 and is only now writing.
            with pytest.raises(PreconditionFailed):
                await repo.update(stored.rename("Second"))

    async def test_duplicate_sku_raises_conflict_not_integrity_error(self, pg_session_factory):
        """The database's exception must not leak past the repository boundary."""
        async with pg_session_factory() as session:
            repo = SqlProductRepository(session)
            await repo.add(Product.create(sku="DUPE", name="A", unit_price=Decimal("1.00")))
            await session.commit()

            with pytest.raises(Conflict):
                await repo.add(Product.create(sku="DUPE", name="B", unit_price=Decimal("2.00")))

    async def test_order_lines_are_replaced_wholesale(self, pg_session_factory):
        async with pg_session_factory() as session:
            customers = SqlCustomerRepository(session)
            products = SqlProductRepository(session)
            orders = SqlOrderRepository(session)

            customer = await customers.add(
                Customer.create(email="lines@example.com", display_name="L")
            )
            product = await products.add(
                Product.create(sku="LINE-1", name="L", unit_price=Decimal("5.00"))
            )
            order = await orders.add(Order.create(customer_id=customer.id))
            await session.commit()

            with_line = await orders.update(order.add_line(product, 2))
            await session.commit()

            emptied = await orders.update(with_line.remove_line(with_line.lines[0].id))
            await session.commit()

            reread = await orders.get(emptied.id)
            assert reread is not None
            assert reread.lines == ()

    async def test_descending_keyset_is_the_mirror_of_ascending(self, pg_session_factory):
        async with pg_session_factory() as session:
            repo = SqlCustomerRepository(session)
            for index in range(5):
                await repo.add(
                    Customer.create(email=f"dir{index}@example.com", display_name=f"D{index}")
                )
            await session.commit()

            ascending = await repo.list_page(limit=5, direction="asc")
            descending = await repo.list_page(limit=5, direction="desc")

            assert [row.id for row in ascending] == [row.id for row in reversed(descending)]

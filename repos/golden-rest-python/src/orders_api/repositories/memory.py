"""In-memory repositories.

Two jobs, and both are load-bearing:

1. Unit tests run the real routers against these, so a router test costs
   milliseconds and no Docker. The SQLAlchemy implementations are then covered by
   the integration suite, which runs the *same* behavioural assertions.
2. ``make dev-nodb`` boots the API with no Postgres at all, so a participant whose
   Docker Desktop is broken at 09:05 on day one is not blocked.

They are deliberately not clever: a dict, a lock, and the same ordering and
optimistic-concurrency semantics the SQL implementation has.
"""

from __future__ import annotations

import asyncio
from datetime import datetime

from integration_platform.errors import Conflict, PreconditionFailed
from orders_api.domain.models import Customer, Order, OrderStatus, Product
from orders_api.repositories.ports import SortDirection


def _sorted(
    rows: list[tuple[datetime, str]], direction: SortDirection
) -> list[tuple[datetime, str]]:
    return sorted(rows, reverse=direction == "desc")


def _after(
    key: tuple[datetime, str], cursor: tuple[datetime, str] | None, direction: SortDirection
) -> bool:
    if cursor is None:
        return True
    return key > cursor if direction == "asc" else key < cursor


class InMemoryCustomerRepository:
    """Dict-backed :class:`~orders_api.repositories.ports.CustomerRepository`."""

    def __init__(self) -> None:
        """Start empty."""
        self._rows: dict[str, Customer] = {}
        self._lock = asyncio.Lock()

    async def get(self, customer_id: str) -> Customer | None:
        """Return the customer, or ``None``."""
        return self._rows.get(customer_id)

    async def get_by_email(self, email: str) -> Customer | None:
        """Return the customer with this email, or ``None``."""
        target = email.strip().lower()
        return next((row for row in self._rows.values() if row.email == target), None)

    async def add(self, customer: Customer) -> Customer:
        """Insert, rejecting a duplicate email."""
        async with self._lock:
            if await self.get_by_email(customer.email) is not None:
                raise Conflict(f"A customer with email {customer.email} already exists")
            self._rows[customer.id] = customer
            return customer

    async def update(self, customer: Customer) -> Customer:
        """Write a new version, checking the optimistic lock."""
        async with self._lock:
            current = self._rows.get(customer.id)
            if current is None:
                raise Conflict(f"Customer {customer.id} no longer exists")
            if current.version != customer.version - 1:
                raise PreconditionFailed(
                    "The customer was modified by someone else; re-read and retry"
                )
            self._rows[customer.id] = customer
            return customer

    async def list_page(
        self,
        *,
        limit: int,
        after: tuple[datetime, str] | None = None,
        offset: int | None = None,
        direction: SortDirection = "asc",
    ) -> list[Customer]:
        """Return a page sorted by ``(created_at, id)``."""
        keys = _sorted([(row.created_at, row.id) for row in self._rows.values()], direction)
        selected = [key for key in keys if _after(key, after, direction)]
        if offset is not None:
            selected = selected[offset:]
        return [self._rows[key[1]] for key in selected[:limit]]

    async def count(self) -> int:
        """Return the row count."""
        return len(self._rows)


class InMemoryProductRepository:
    """Dict-backed :class:`~orders_api.repositories.ports.ProductRepository`."""

    def __init__(self) -> None:
        """Start empty."""
        self._rows: dict[str, Product] = {}
        self._lock = asyncio.Lock()

    async def get(self, product_id: str) -> Product | None:
        """Return the product, or ``None``."""
        return self._rows.get(product_id)

    async def get_by_sku(self, sku: str) -> Product | None:
        """Return the product with this SKU, or ``None``."""
        target = sku.strip().upper()
        return next((row for row in self._rows.values() if row.sku == target), None)

    async def add(self, product: Product) -> Product:
        """Insert, rejecting a duplicate SKU."""
        async with self._lock:
            if await self.get_by_sku(product.sku) is not None:
                raise Conflict(f"A product with SKU {product.sku} already exists")
            self._rows[product.id] = product
            return product

    async def update(self, product: Product) -> Product:
        """Write a new version, checking the optimistic lock."""
        async with self._lock:
            current = self._rows.get(product.id)
            if current is None:
                raise Conflict(f"Product {product.id} no longer exists")
            if current.version != product.version - 1:
                raise PreconditionFailed(
                    "The product was modified by someone else; re-read and retry"
                )
            self._rows[product.id] = product
            return product

    async def list_page(
        self,
        *,
        limit: int,
        after: tuple[datetime, str] | None = None,
        offset: int | None = None,
        active: bool | None = None,
        direction: SortDirection = "asc",
    ) -> list[Product]:
        """Return a page, optionally filtered by ``active``."""
        rows = [row for row in self._rows.values() if active is None or row.active == active]
        keys = _sorted([(row.created_at, row.id) for row in rows], direction)
        selected = [key for key in keys if _after(key, after, direction)]
        if offset is not None:
            selected = selected[offset:]
        return [self._rows[key[1]] for key in selected[:limit]]

    async def count(self, *, active: bool | None = None) -> int:
        """Return the number of matching products."""
        return len([r for r in self._rows.values() if active is None or r.active == active])


class InMemoryOrderRepository:
    """Dict-backed :class:`~orders_api.repositories.ports.OrderRepository`."""

    def __init__(self) -> None:
        """Start empty."""
        self._rows: dict[str, Order] = {}
        self._lock = asyncio.Lock()

    async def get(self, order_id: str) -> Order | None:
        """Return the order, or ``None``."""
        return self._rows.get(order_id)

    async def add(self, order: Order) -> Order:
        """Insert an order."""
        async with self._lock:
            if order.id in self._rows:
                raise Conflict(f"Order {order.id} already exists")
            self._rows[order.id] = order
            return order

    async def update(self, order: Order) -> Order:
        """Write a new version, checking the optimistic lock."""
        async with self._lock:
            current = self._rows.get(order.id)
            if current is None:
                raise Conflict(f"Order {order.id} no longer exists")
            if current.version != order.version - 1:
                raise PreconditionFailed(
                    "The order was modified by someone else; re-read and retry"
                )
            self._rows[order.id] = order
            return order

    def _matches(
        self,
        row: Order,
        *,
        customer_id: str | None,
        status: OrderStatus | None,
        created_after: datetime | None,
        created_before: datetime | None,
    ) -> bool:
        if customer_id is not None and row.customer_id != customer_id:
            return False
        if status is not None and row.status is not status:
            return False
        if created_after is not None and row.created_at <= created_after:
            return False
        return not (created_before is not None and row.created_at >= created_before)

    async def list_page(
        self,
        *,
        limit: int,
        after: tuple[datetime, str] | None = None,
        offset: int | None = None,
        customer_id: str | None = None,
        status: OrderStatus | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
        direction: SortDirection = "asc",
    ) -> list[Order]:
        """Return a page matching the allowlisted filters."""
        rows = [
            row
            for row in self._rows.values()
            if self._matches(
                row,
                customer_id=customer_id,
                status=status,
                created_after=created_after,
                created_before=created_before,
            )
        ]
        keys = _sorted([(row.created_at, row.id) for row in rows], direction)
        selected = [key for key in keys if _after(key, after, direction)]
        if offset is not None:
            selected = selected[offset:]
        return [self._rows[key[1]] for key in selected[:limit]]

    async def count(
        self,
        *,
        customer_id: str | None = None,
        status: OrderStatus | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
    ) -> int:
        """Return the number of matching orders."""
        return len(
            [
                row
                for row in self._rows.values()
                if self._matches(
                    row,
                    customer_id=customer_id,
                    status=status,
                    created_after=created_after,
                    created_before=created_before,
                )
            ]
        )

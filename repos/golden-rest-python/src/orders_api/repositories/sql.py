"""SQLAlchemy implementations of the repository ports.

The only module in the service that knows SQL exists. Routers import the Protocols
in :mod:`orders_api.repositories.ports`; swapping this for the in-memory version is
a one-line change in :mod:`orders_api.api.deps`.

Optimistic concurrency is done with a version column and a conditional ``UPDATE``:
``WHERE id = :id AND version = :expected``. A zero-row result means somebody else
won, and the caller gets 412 rather than a silently lost write.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import Select, and_, func, select, tuple_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from integration_platform.errors import Conflict, PreconditionFailed
from orders_api.domain.models import Customer, Order, OrderLine, OrderStatus, Product
from orders_api.repositories.ports import SortDirection
from orders_api.repositories.tables import CustomerRow, OrderLineRow, OrderRow, ProductRow


def _keyset(
    statement: Select[Any],
    row_type: type[CustomerRow] | type[ProductRow] | type[OrderRow],
    after: tuple[datetime, str] | None,
    direction: SortDirection,
) -> Select[Any]:
    """Apply ``ORDER BY (created_at, id)`` and the ``after`` predicate.

    ``tuple_() > (a, b)`` is row-value comparison. It is both shorter and faster
    than the ``created_at > :t OR (created_at = :t AND id > :i)`` expansion people
    usually write by hand, and Postgres can satisfy it straight from the index.
    """
    key = tuple_(row_type.created_at, row_type.id)
    if after is not None:
        statement = statement.where(key > after if direction == "asc" else key < after)
    order = (
        (row_type.created_at.asc(), row_type.id.asc())
        if direction == "asc"
        else (row_type.created_at.desc(), row_type.id.desc())
    )
    return statement.order_by(*order)


# ------------------------------------------------------------------- mapping


def _to_customer(row: CustomerRow) -> Customer:
    return Customer(
        id=row.id,
        email=row.email,
        display_name=row.display_name,
        created_at=row.created_at,
        updated_at=row.updated_at,
        version=row.version,
    )


def _to_product(row: ProductRow) -> Product:
    return Product(
        id=row.id,
        sku=row.sku,
        name=row.name,
        unit_price=row.unit_price,
        active=row.active,
        created_at=row.created_at,
        updated_at=row.updated_at,
        version=row.version,
    )


def _to_order(row: OrderRow) -> Order:
    return Order(
        id=row.id,
        customer_id=row.customer_id,
        status=OrderStatus(row.status),
        currency=row.currency,
        lines=tuple(
            OrderLine(
                id=line.id,
                product_id=line.product_id,
                sku=line.sku,
                quantity=line.quantity,
                unit_price=line.unit_price,
            )
            for line in row.lines
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
        placed_at=row.placed_at,
        version=row.version,
    )


# --------------------------------------------------------------- repositories


class SqlCustomerRepository:
    """Postgres-backed customers."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to a request-scoped session."""
        self._session = session

    async def get(self, customer_id: str) -> Customer | None:
        """Return the customer, or ``None``."""
        row = await self._session.get(CustomerRow, customer_id)
        return _to_customer(row) if row else None

    async def get_by_email(self, email: str) -> Customer | None:
        """Return the customer with this email, or ``None``."""
        statement = select(CustomerRow).where(CustomerRow.email == email.strip().lower())
        row = (await self._session.execute(statement)).scalar_one_or_none()
        return _to_customer(row) if row else None

    async def add(self, customer: Customer) -> Customer:
        """Insert, letting the unique index -- not a prior SELECT -- detect duplicates.

        Checking first and inserting second is a race. The constraint is the only
        thing that is actually atomic, so we catch its violation.
        """
        self._session.add(
            CustomerRow(
                id=customer.id,
                email=customer.email,
                display_name=customer.display_name,
                created_at=customer.created_at,
                updated_at=customer.updated_at,
                version=customer.version,
            )
        )
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise Conflict(f"A customer with email {customer.email} already exists") from exc
        return customer

    async def update(self, customer: Customer) -> Customer:
        """Write a new version under an optimistic lock."""
        row = await self._session.get(CustomerRow, customer.id, with_for_update=True)
        if row is None:
            raise Conflict(f"Customer {customer.id} no longer exists")
        if row.version != customer.version - 1:
            raise PreconditionFailed("The customer was modified by someone else; re-read and retry")
        row.display_name = customer.display_name
        row.updated_at = customer.updated_at
        row.version = customer.version
        await self._session.flush()
        return customer

    async def list_page(
        self,
        *,
        limit: int,
        after: tuple[datetime, str] | None = None,
        offset: int | None = None,
        direction: SortDirection = "asc",
    ) -> list[Customer]:
        """Return a page of customers."""
        statement = _keyset(select(CustomerRow), CustomerRow, after, direction).limit(limit)
        if offset is not None:
            statement = statement.offset(offset)
        rows = (await self._session.execute(statement)).scalars().all()
        return [_to_customer(row) for row in rows]

    async def count(self) -> int:
        """Return the row count."""
        total = await self._session.scalar(select(func.count()).select_from(CustomerRow))
        return int(total or 0)


class SqlProductRepository:
    """Postgres-backed products."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to a request-scoped session."""
        self._session = session

    async def get(self, product_id: str) -> Product | None:
        """Return the product, or ``None``."""
        row = await self._session.get(ProductRow, product_id)
        return _to_product(row) if row else None

    async def get_by_sku(self, sku: str) -> Product | None:
        """Return the product with this SKU, or ``None``."""
        statement = select(ProductRow).where(ProductRow.sku == sku.strip().upper())
        row = (await self._session.execute(statement)).scalar_one_or_none()
        return _to_product(row) if row else None

    async def add(self, product: Product) -> Product:
        """Insert, catching the SKU uniqueness violation."""
        self._session.add(
            ProductRow(
                id=product.id,
                sku=product.sku,
                name=product.name,
                unit_price=product.unit_price,
                active=product.active,
                created_at=product.created_at,
                updated_at=product.updated_at,
                version=product.version,
            )
        )
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise Conflict(f"A product with SKU {product.sku} already exists") from exc
        return product

    async def update(self, product: Product) -> Product:
        """Write a new version under an optimistic lock."""
        row = await self._session.get(ProductRow, product.id, with_for_update=True)
        if row is None:
            raise Conflict(f"Product {product.id} no longer exists")
        if row.version != product.version - 1:
            raise PreconditionFailed("The product was modified by someone else; re-read and retry")
        row.name = product.name
        row.unit_price = product.unit_price
        row.active = product.active
        row.updated_at = product.updated_at
        row.version = product.version
        await self._session.flush()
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
        """Return a page of products."""
        statement = select(ProductRow)
        if active is not None:
            statement = statement.where(ProductRow.active == active)
        statement = _keyset(statement, ProductRow, after, direction).limit(limit)
        if offset is not None:
            statement = statement.offset(offset)
        rows = (await self._session.execute(statement)).scalars().all()
        return [_to_product(row) for row in rows]

    async def count(self, *, active: bool | None = None) -> int:
        """Return the number of matching products."""
        statement = select(func.count()).select_from(ProductRow)
        if active is not None:
            statement = statement.where(ProductRow.active == active)
        return int(await self._session.scalar(statement) or 0)


class SqlOrderRepository:
    """Postgres-backed orders, with their lines."""

    def __init__(self, session: AsyncSession) -> None:
        """Bind to a request-scoped session."""
        self._session = session

    async def get(self, order_id: str) -> Order | None:
        """Return the order with its lines, or ``None``."""
        row = await self._session.get(OrderRow, order_id)
        return _to_order(row) if row else None

    async def add(self, order: Order) -> Order:
        """Insert the order and its lines."""
        self._session.add(
            OrderRow(
                id=order.id,
                customer_id=order.customer_id,
                status=order.status.value,
                currency=order.currency,
                created_at=order.created_at,
                updated_at=order.updated_at,
                placed_at=order.placed_at,
                version=order.version,
                lines=[
                    OrderLineRow(
                        id=line.id,
                        order_id=order.id,
                        product_id=line.product_id,
                        sku=line.sku,
                        quantity=line.quantity,
                        unit_price=line.unit_price,
                    )
                    for line in order.lines
                ],
            )
        )
        try:
            await self._session.flush()
        except IntegrityError as exc:
            await self._session.rollback()
            raise Conflict("The order could not be stored; check the customer exists") from exc
        return order

    async def update(self, order: Order) -> Order:
        """Replace the order and its lines under an optimistic lock."""
        row = await self._session.get(OrderRow, order.id, with_for_update=True)
        if row is None:
            raise Conflict(f"Order {order.id} no longer exists")
        if row.version != order.version - 1:
            raise PreconditionFailed("The order was modified by someone else; re-read and retry")

        row.status = order.status.value
        row.currency = order.currency
        row.updated_at = order.updated_at
        row.placed_at = order.placed_at
        row.version = order.version
        # Replace wholesale: orders are small and this keeps the aggregate honest.
        # If an order ever grows to thousands of lines, diff instead -- and revisit
        # whether it should still be one aggregate.
        row.lines = [
            OrderLineRow(
                id=line.id,
                order_id=order.id,
                product_id=line.product_id,
                sku=line.sku,
                quantity=line.quantity,
                unit_price=line.unit_price,
            )
            for line in order.lines
        ]
        await self._session.flush()
        return order

    def _filters(
        self,
        *,
        customer_id: str | None,
        status: OrderStatus | None,
        created_after: datetime | None,
        created_before: datetime | None,
    ) -> list[Any]:
        clauses: list[Any] = []
        if customer_id is not None:
            clauses.append(OrderRow.customer_id == customer_id)
        if status is not None:
            clauses.append(OrderRow.status == status.value)
        if created_after is not None:
            clauses.append(OrderRow.created_at > created_after)
        if created_before is not None:
            clauses.append(OrderRow.created_at < created_before)
        return clauses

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
        """Return a page of orders matching the allowlisted filters."""
        clauses = self._filters(
            customer_id=customer_id,
            status=status,
            created_after=created_after,
            created_before=created_before,
        )
        statement = select(OrderRow)
        if clauses:
            statement = statement.where(and_(*clauses))
        statement = _keyset(statement, OrderRow, after, direction).limit(limit)
        if offset is not None:
            statement = statement.offset(offset)
        rows = (await self._session.execute(statement)).scalars().all()
        return [_to_order(row) for row in rows]

    async def count(
        self,
        *,
        customer_id: str | None = None,
        status: OrderStatus | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
    ) -> int:
        """Return the number of matching orders."""
        clauses = self._filters(
            customer_id=customer_id,
            status=status,
            created_after=created_after,
            created_before=created_before,
        )
        statement = select(func.count()).select_from(OrderRow)
        if clauses:
            statement = statement.where(and_(*clauses))
        return int(await self._session.scalar(statement) or 0)


__all__ = [
    "SqlCustomerRepository",
    "SqlOrderRepository",
    "SqlProductRepository",
]

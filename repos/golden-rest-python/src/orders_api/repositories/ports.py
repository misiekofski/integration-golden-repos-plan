"""Repository ports -- the interfaces the routers depend on.

Doc 02: "persistence; the only place SQL lives". The routers depend on these
Protocols, never on SQLAlchemy, which is what lets the unit tests run against the
in-memory implementation in milliseconds and the integration tests run the same
assertions against real Postgres via testcontainers.

Keyset pagination is expressed here as ``after``: the repository is handed the last
``(created_at, id)`` it returned and asked for rows strictly after it. It is never
handed an offset-into-a-sorted-set, because that is the thing cursors exist to avoid.
"""

from __future__ import annotations

from datetime import datetime
from typing import Literal, Protocol

from orders_api.domain.models import Customer, Order, OrderStatus, Product

SortDirection = Literal["asc", "desc"]


class CustomerRepository(Protocol):
    """Persistence for :class:`~orders_api.domain.models.Customer`."""

    async def get(self, customer_id: str) -> Customer | None:
        """Return the customer, or ``None`` if there is no such ID."""
        ...

    async def get_by_email(self, email: str) -> Customer | None:
        """Return the customer with this email, or ``None``."""
        ...

    async def add(self, customer: Customer) -> Customer:
        """Insert a customer. Raises ``Conflict`` if the email is taken."""
        ...

    async def update(self, customer: Customer) -> Customer:
        """Write a new version. Raises ``PreconditionFailed`` on a version clash."""
        ...

    async def list_page(
        self,
        *,
        limit: int,
        after: tuple[datetime, str] | None = None,
        offset: int | None = None,
        direction: SortDirection = "asc",
    ) -> list[Customer]:
        """Return up to ``limit`` customers, sorted by ``(created_at, id)``.

        Callers pass ``limit + 1`` and use the extra row to detect a next page.
        """
        ...

    async def count(self) -> int:
        """Return the total number of customers. Only used by offset pagination."""
        ...


class ProductRepository(Protocol):
    """Persistence for :class:`~orders_api.domain.models.Product`."""

    async def get(self, product_id: str) -> Product | None:
        """Return the product, or ``None``."""
        ...

    async def get_by_sku(self, sku: str) -> Product | None:
        """Return the product with this SKU, or ``None``."""
        ...

    async def add(self, product: Product) -> Product:
        """Insert a product. Raises ``Conflict`` if the SKU is taken."""
        ...

    async def update(self, product: Product) -> Product:
        """Write a new version."""
        ...

    async def list_page(
        self,
        *,
        limit: int,
        after: tuple[datetime, str] | None = None,
        offset: int | None = None,
        active: bool | None = None,
        direction: SortDirection = "asc",
    ) -> list[Product]:
        """Return up to ``limit`` products, optionally filtered by ``active``."""
        ...

    async def count(self, *, active: bool | None = None) -> int:
        """Return the number of matching products."""
        ...


class OrderRepository(Protocol):
    """Persistence for :class:`~orders_api.domain.models.Order` and its lines."""

    async def get(self, order_id: str) -> Order | None:
        """Return the order with its lines, or ``None``."""
        ...

    async def add(self, order: Order) -> Order:
        """Insert an order and its lines."""
        ...

    async def update(self, order: Order) -> Order:
        """Replace an order and its lines. Raises ``PreconditionFailed`` on a clash."""
        ...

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
        """Return up to ``limit`` orders matching the allowlisted filters.

        Every filter here is a named parameter with a type. That is the entire
        argument against a generic filter grammar, expressed as a function signature:
        each one of these is indexable, cacheable and reviewable in a PR diff.
        """
        ...

    async def count(
        self,
        *,
        customer_id: str | None = None,
        status: OrderStatus | None = None,
        created_after: datetime | None = None,
        created_before: datetime | None = None,
    ) -> int:
        """Return the number of matching orders."""
        ...

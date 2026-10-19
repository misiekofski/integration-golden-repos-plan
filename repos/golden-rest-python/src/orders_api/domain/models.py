"""Domain entities and the rules that govern them.

No framework imports in this package -- no FastAPI, no SQLAlchemy, no Pydantic.
That constraint is the point of the layer: these rules are testable without a web
server or a database, and the same four entities reappear in the GraphQL repo as a
graph and in the ETL repo as a pipeline (see the README's note on the shared domain).

``Customer``, ``Product``, ``Order``, ``OrderLine``.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from typing import Self

from integration_platform.errors import Conflict, ValidationFailed

MONEY = Decimal("0.01")
MAX_ORDER_LINES = 200


def now() -> datetime:
    """Return an aware UTC timestamp.

    A single source of 'now' is what makes time-dependent rules testable; nothing in
    this package calls ``datetime.now()`` directly.
    """
    return datetime.now(UTC)


def new_id() -> str:
    """Mint an entity identifier.

    UUIDv7 would sort by creation time and make the keyset cursor trivial; the
    stdlib does not have it in 3.12, so we pair a UUIDv4 with ``created_at`` in the
    sort key instead. ADR 0002 records the trade-off.
    """
    return str(uuid.uuid4())


def money(value: Decimal | int | str) -> Decimal:
    """Normalise to two decimal places, half-up.

    Floats never touch money in this codebase. The repository layer stores
    ``NUMERIC(12, 2)`` and the API serialises as a JSON string for the same reason.
    """
    return Decimal(value).quantize(MONEY, rounding=ROUND_HALF_UP)


class OrderStatus(StrEnum):
    """Lifecycle of an order.

    The transition table below is the whole business rule set. Keeping it as data
    rather than a pile of ``if`` statements is what lets the lab add a state without
    hunting through handlers.
    """

    DRAFT = "DRAFT"
    PLACED = "PLACED"
    FULFILLED = "FULFILLED"
    CANCELLED = "CANCELLED"


_ALLOWED_TRANSITIONS: dict[OrderStatus, frozenset[OrderStatus]] = {
    OrderStatus.DRAFT: frozenset({OrderStatus.PLACED, OrderStatus.CANCELLED}),
    OrderStatus.PLACED: frozenset({OrderStatus.FULFILLED, OrderStatus.CANCELLED}),
    OrderStatus.FULFILLED: frozenset(),
    OrderStatus.CANCELLED: frozenset(),
}


@dataclass(frozen=True, slots=True)
class Customer:
    """Someone who places orders."""

    id: str
    email: str
    display_name: str
    created_at: datetime
    updated_at: datetime
    version: int = 1

    @classmethod
    def create(cls, *, email: str, display_name: str) -> Self:
        """Create a customer, validating the invariants that are not type-level."""
        normalised = email.strip().lower()
        if "@" not in normalised or normalised.startswith("@") or normalised.endswith("@"):
            raise ValidationFailed("email must be a valid address")
        if not display_name.strip():
            raise ValidationFailed("displayName must not be blank")
        timestamp = now()
        return cls(
            id=new_id(),
            email=normalised,
            display_name=display_name.strip(),
            created_at=timestamp,
            updated_at=timestamp,
        )

    def rename(self, display_name: str) -> Self:
        """Return a copy with a new display name and a bumped version."""
        if not display_name.strip():
            raise ValidationFailed("displayName must not be blank")
        return replace(
            self, display_name=display_name.strip(), updated_at=now(), version=self.version + 1
        )


@dataclass(frozen=True, slots=True)
class Product:
    """Something that can appear on an order line.

    This is the entity Module 1's lab asks participants to expose: the domain and
    repository layers are stubbed on the lab branch, the tests are written, and the
    contract fragment is theirs to design. See doc 07.
    """

    id: str
    sku: str
    name: str
    unit_price: Decimal
    active: bool
    created_at: datetime
    updated_at: datetime
    version: int = 1

    @classmethod
    def create(cls, *, sku: str, name: str, unit_price: Decimal) -> Self:
        """Create a product."""
        normalised_sku = sku.strip().upper()
        if not normalised_sku:
            raise ValidationFailed("sku must not be blank")
        if not name.strip():
            raise ValidationFailed("name must not be blank")
        price = money(unit_price)
        if price < 0:
            raise ValidationFailed("unitPrice must not be negative")
        timestamp = now()
        return cls(
            id=new_id(),
            sku=normalised_sku,
            name=name.strip(),
            unit_price=price,
            active=True,
            created_at=timestamp,
            updated_at=timestamp,
        )

    def deactivate(self) -> Self:
        """Return a copy that can no longer be added to new orders."""
        return replace(self, active=False, updated_at=now(), version=self.version + 1)


@dataclass(frozen=True, slots=True)
class OrderLine:
    """One product, one quantity, on one order.

    ``unit_price`` is copied from the product at the moment the line is created, not
    joined at read time: an order is a historical record and must not change when a
    price list does. This trips people up often enough to be worth saying in the lab.
    """

    id: str
    product_id: str
    sku: str
    quantity: int
    unit_price: Decimal

    @classmethod
    def create(cls, *, product: Product, quantity: int) -> Self:
        """Create a line from a product snapshot."""
        if quantity < 1:
            raise ValidationFailed("quantity must be at least 1")
        if not product.active:
            raise Conflict(f"Product {product.sku} is not available for ordering")
        return cls(
            id=new_id(),
            product_id=product.id,
            sku=product.sku,
            quantity=quantity,
            unit_price=product.unit_price,
        )

    @property
    def line_total(self) -> Decimal:
        """Return quantity times unit price."""
        return money(self.unit_price * self.quantity)


@dataclass(frozen=True, slots=True)
class Order:
    """A customer's order, with its lines and its lifecycle."""

    id: str
    customer_id: str
    status: OrderStatus
    currency: str
    lines: tuple[OrderLine, ...]
    created_at: datetime
    updated_at: datetime
    placed_at: datetime | None = None
    version: int = 1
    tags: tuple[str, ...] = field(default_factory=tuple)

    @classmethod
    def create(cls, *, customer_id: str, currency: str = "EUR") -> Self:
        """Open an empty draft order."""
        code = currency.strip().upper()
        if len(code) != 3 or not code.isalpha():
            raise ValidationFailed("currency must be a three-letter ISO 4217 code")
        timestamp = now()
        return cls(
            id=new_id(),
            customer_id=customer_id,
            status=OrderStatus.DRAFT,
            currency=code,
            lines=(),
            created_at=timestamp,
            updated_at=timestamp,
        )

    @property
    def total(self) -> Decimal:
        """Return the order total."""
        return money(sum((line.line_total for line in self.lines), Decimal("0")))

    def add_line(self, product: Product, quantity: int) -> Self:
        """Add a line, or increase the quantity of an existing one for the same product.

        Merging rather than appending keeps the order idempotent-ish under a client
        that retries, and avoids the "same SKU on four lines" support ticket.
        """
        self._require_mutable()
        if len(self.lines) >= MAX_ORDER_LINES:
            raise ValidationFailed(f"An order may not exceed {MAX_ORDER_LINES} lines")

        existing = next((line for line in self.lines if line.product_id == product.id), None)
        if existing is not None:
            merged = replace(existing, quantity=existing.quantity + quantity)
            if merged.quantity < 1:
                raise ValidationFailed("quantity must be at least 1")
            lines = tuple(merged if line.id == existing.id else line for line in self.lines)
        else:
            lines = (*self.lines, OrderLine.create(product=product, quantity=quantity))

        return replace(self, lines=lines, updated_at=now(), version=self.version + 1)

    def remove_line(self, line_id: str) -> Self:
        """Remove a line by ID."""
        self._require_mutable()
        remaining = tuple(line for line in self.lines if line.id != line_id)
        if len(remaining) == len(self.lines):
            raise ValidationFailed(f"Order has no line {line_id}")
        return replace(self, lines=remaining, updated_at=now(), version=self.version + 1)

    def transition_to(self, target: OrderStatus) -> Self:
        """Move the order to ``target``, or explain why that is not allowed.

        The error is a 409 with the current and requested state named, because
        "Conflict" on its own sends the caller to read source code.
        """
        if target not in _ALLOWED_TRANSITIONS[self.status]:
            raise Conflict(f"An order in state {self.status.value} cannot move to {target.value}")
        if target is OrderStatus.PLACED and not self.lines:
            raise Conflict("An order must have at least one line before it can be placed")
        timestamp = now()
        return replace(
            self,
            status=target,
            placed_at=timestamp if target is OrderStatus.PLACED else self.placed_at,
            updated_at=timestamp,
            version=self.version + 1,
        )

    def _require_mutable(self) -> None:
        if self.status is not OrderStatus.DRAFT:
            raise Conflict(f"An order in state {self.status.value} can no longer be edited")

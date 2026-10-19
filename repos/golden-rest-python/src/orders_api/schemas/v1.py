"""Pydantic request and response models for ``/v1``.

Versioned by module, not by a flag: ``/v2`` gets ``schemas/v2.py`` and the two
evolve independently. That is the whole point of the URL major version -- see
``docs/adr/0003-api-versioning.md``.

Two conventions the Spectral ruleset enforces and that are worth knowing before you
add a field:

* **Every property has a ``description``.** It becomes the OpenAPI documentation and
  the generated client's docstring. A field nobody can describe is a field nobody
  should add.
* **Money is a string**, never a float. ``"19.99"`` survives JSON round-trips;
  ``19.99`` does not.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_serializer

from orders_api.domain.models import Customer, Order, OrderLine, OrderStatus, Product


class ApiModel(BaseModel):
    """Base for every wire model: camelCase out, no silent extra fields in."""

    model_config = ConfigDict(
        populate_by_name=True,
        extra="forbid",
        str_strip_whitespace=True,
        from_attributes=True,
    )


Money = Annotated[Decimal, Field(ge=0, decimal_places=2, max_digits=12)]


# ------------------------------------------------------------------ customers


class CustomerCreate(ApiModel):
    """Request body for creating a customer."""

    email: EmailStr = Field(description="Primary contact address; unique per customer.")
    display_name: str = Field(
        min_length=1,
        max_length=200,
        serialization_alias="displayName",
        validation_alias="displayName",
        description="Name shown in interfaces. Not required to be unique.",
    )


class CustomerUpdate(ApiModel):
    """Request body for renaming a customer."""

    display_name: str = Field(
        min_length=1,
        max_length=200,
        serialization_alias="displayName",
        validation_alias="displayName",
        description="Replacement display name.",
    )


class CustomerRead(ApiModel):
    """A customer as returned by the API."""

    id: str = Field(description="Server-assigned identifier.")
    email: EmailStr = Field(description="Primary contact address.")
    display_name: str = Field(
        serialization_alias="displayName", description="Name shown in interfaces."
    )
    created_at: datetime = Field(
        serialization_alias="createdAt", description="When the customer was created (UTC)."
    )
    updated_at: datetime = Field(
        serialization_alias="updatedAt", description="When it last changed (UTC)."
    )
    version: int = Field(description="Optimistic-concurrency version; send it back as `If-Match`.")

    @classmethod
    def from_domain(cls, customer: Customer) -> Self:
        """Project the domain entity onto the wire model."""
        return cls(
            id=customer.id,
            email=customer.email,
            display_name=customer.display_name,
            created_at=customer.created_at,
            updated_at=customer.updated_at,
            version=customer.version,
        )


# ------------------------------------------------------------------- products


class ProductCreate(ApiModel):
    """Request body for creating a product."""

    sku: str = Field(
        min_length=1, max_length=64, description="Stock-keeping unit; unique, upper-cased."
    )
    name: str = Field(min_length=1, max_length=200, description="Human-readable product name.")
    unit_price: Money = Field(
        serialization_alias="unitPrice",
        validation_alias="unitPrice",
        description="Price per unit in the catalogue currency, as a decimal string.",
    )


class ProductRead(ApiModel):
    """A product as returned by the API."""

    id: str = Field(description="Server-assigned identifier.")
    sku: str = Field(description="Stock-keeping unit.")
    name: str = Field(description="Human-readable product name.")
    unit_price: Decimal = Field(
        serialization_alias="unitPrice", description="Current price per unit."
    )
    active: bool = Field(description="Whether the product may be added to new orders.")
    created_at: datetime = Field(serialization_alias="createdAt", description="Created (UTC).")
    updated_at: datetime = Field(serialization_alias="updatedAt", description="Updated (UTC).")
    version: int = Field(description="Optimistic-concurrency version.")

    @field_serializer("unit_price")
    def _price_as_string(self, value: Decimal) -> str:
        """Serialise money as a string so no JSON parser turns it into a float."""
        return f"{value:.2f}"

    @classmethod
    def from_domain(cls, product: Product) -> Self:
        """Project the domain entity onto the wire model."""
        return cls(
            id=product.id,
            sku=product.sku,
            name=product.name,
            unit_price=product.unit_price,
            active=product.active,
            created_at=product.created_at,
            updated_at=product.updated_at,
            version=product.version,
        )


# --------------------------------------------------------------------- orders


class OrderCreate(ApiModel):
    """Request body for opening a draft order."""

    customer_id: str = Field(
        serialization_alias="customerId",
        validation_alias="customerId",
        description="Customer the order belongs to. Must already exist.",
    )
    currency: str = Field(
        default="EUR",
        min_length=3,
        max_length=3,
        description="ISO 4217 code. Fixed for the life of the order.",
    )


class OrderLineCreate(ApiModel):
    """Request body for adding a line to a draft order."""

    product_id: str = Field(
        serialization_alias="productId",
        validation_alias="productId",
        description="Product to add. Must be active.",
    )
    quantity: int = Field(
        ge=1,
        le=10_000,
        description="Units to add. Adding a product already on the order increases it.",
    )


class OrderStatusUpdate(ApiModel):
    """Request body for moving an order through its lifecycle."""

    status: OrderStatus = Field(
        description=(
            "Target state. Legal transitions: DRAFT to PLACED or CANCELLED; "
            "PLACED to FULFILLED or CANCELLED. Anything else returns 409."
        )
    )


class OrderLineRead(ApiModel):
    """A line on an order."""

    id: str = Field(description="Line identifier, unique within the order.")
    product_id: str = Field(serialization_alias="productId", description="Product ordered.")
    sku: str = Field(description="SKU as it was at the time of ordering.")
    quantity: int = Field(description="Units ordered.")
    unit_price: Decimal = Field(
        serialization_alias="unitPrice",
        description="Price per unit captured when the line was created, not current price.",
    )
    line_total: Decimal = Field(
        serialization_alias="lineTotal", description="quantity x unitPrice."
    )

    @field_serializer("unit_price", "line_total")
    def _money_as_string(self, value: Decimal) -> str:
        """Serialise money as a string."""
        return f"{value:.2f}"

    @classmethod
    def from_domain(cls, line: OrderLine) -> Self:
        """Project the domain entity onto the wire model."""
        return cls(
            id=line.id,
            product_id=line.product_id,
            sku=line.sku,
            quantity=line.quantity,
            unit_price=line.unit_price,
            line_total=line.line_total,
        )


class OrderRead(ApiModel):
    """An order as returned by the API."""

    id: str = Field(description="Server-assigned identifier.")
    customer_id: str = Field(serialization_alias="customerId", description="Owning customer.")
    status: OrderStatus = Field(description="Current lifecycle state.")
    currency: str = Field(description="ISO 4217 code.")
    lines: list[OrderLineRead] = Field(description="Order lines, in creation order.")
    total: Decimal = Field(description="Sum of all line totals.")
    created_at: datetime = Field(serialization_alias="createdAt", description="Created (UTC).")
    updated_at: datetime = Field(serialization_alias="updatedAt", description="Updated (UTC).")
    placed_at: datetime | None = Field(
        default=None, serialization_alias="placedAt", description="When placed (UTC), if placed."
    )
    version: int = Field(description="Optimistic-concurrency version.")

    @field_serializer("total")
    def _total_as_string(self, value: Decimal) -> str:
        """Serialise money as a string."""
        return f"{value:.2f}"

    @classmethod
    def from_domain(cls, order: Order) -> Self:
        """Project the domain entity onto the wire model."""
        return cls(
            id=order.id,
            customer_id=order.customer_id,
            status=order.status,
            currency=order.currency,
            lines=[OrderLineRead.from_domain(line) for line in order.lines],
            total=order.total,
            created_at=order.created_at,
            updated_at=order.updated_at,
            placed_at=order.placed_at,
            version=order.version,
        )


# ------------------------------------------------------- async export / webhooks


class ExportCreate(ApiModel):
    """Request body for requesting an order export."""

    format: str = Field(
        default="csv",
        pattern="^(csv|json)$",
        description="Export format. `csv` or `json`.",
    )
    callback_url: str | None = Field(
        default=None,
        serialization_alias="callbackUrl",
        validation_alias="callbackUrl",
        max_length=2048,
        description=(
            "Optional HTTPS URL to notify on completion. Overrides registered "
            "webhooks for this export only."
        ),
    )


class ExportRead(ApiModel):
    """The status of an asynchronous export job."""

    id: str = Field(description="Export job identifier.")
    order_id: str = Field(serialization_alias="orderId", description="Order being exported.")
    status: str = Field(description="One of `PENDING`, `RUNNING`, `SUCCEEDED`, `FAILED`.")
    format: str = Field(description="Requested format.")
    requested_at: datetime = Field(
        serialization_alias="requestedAt", description="When the job was accepted (UTC)."
    )
    completed_at: datetime | None = Field(
        default=None, serialization_alias="completedAt", description="When it finished (UTC)."
    )
    result_url: str | None = Field(
        default=None,
        serialization_alias="resultUrl",
        description="Where to fetch the result once `SUCCEEDED`.",
    )
    error_code: str | None = Field(
        default=None,
        serialization_alias="errorCode",
        description="Error code from the shared taxonomy if `FAILED`.",
    )


class WebhookCreate(ApiModel):
    """Request body for registering a webhook endpoint."""

    url: str = Field(
        min_length=8,
        max_length=2048,
        description="HTTPS endpoint to POST to. Plain HTTP is rejected.",
    )
    events: list[str] = Field(
        min_length=1,
        description="Event types to receive, e.g. `order.exported`, `order.placed`.",
    )


class WebhookRead(ApiModel):
    """A registered webhook endpoint.

    The signing secret is returned **once**, on creation, and never again -- the
    same rule any credential-issuing API should follow.
    """

    id: str = Field(description="Subscription identifier.")
    url: str = Field(description="Endpoint that receives deliveries.")
    events: list[str] = Field(description="Event types subscribed to.")
    created_at: datetime = Field(serialization_alias="createdAt", description="Created (UTC).")
    secret: str | None = Field(
        default=None,
        description=(
            "HMAC-SHA256 signing secret. Returned only in the 201 response to "
            "registration; store it, because it cannot be retrieved later."
        ),
    )

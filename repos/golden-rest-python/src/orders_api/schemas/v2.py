"""Pydantic models for ``/v2``.

A separate module from ``v1``, importing nothing from it. The duplication between
``OrderLineRead`` here and in v1 is the point: the two versions must be free to
diverge, and a shared base class would quietly couple them so that a v2 change
breaks v1. Versioned wire models are one of the few places where copying is correct.
"""

from __future__ import annotations

from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_serializer

from orders_api.domain.models import Order, OrderStatus

TAX_RATE = Decimal("0.21")
"""Placeholder rate. Real tax handling is per-jurisdiction and belongs in a service
of its own -- the point here is the shape of the response, not the arithmetic."""


class ApiModelV2(BaseModel):
    """Base for v2 wire models."""

    model_config = ConfigDict(populate_by_name=True, extra="forbid", from_attributes=True)


class OrderTotals(ApiModelV2):
    """The breakdown that replaced v1's single ``total`` string."""

    net: Decimal = Field(description="Total before tax.")
    tax: Decimal = Field(description="Tax amount.")
    gross: Decimal = Field(description="Total including tax. Equals v1's `total`.")

    @field_serializer("net", "tax", "gross")
    def _money_as_string(self, value: Decimal) -> str:
        """Serialise money as a string."""
        return f"{value:.2f}"


class OrderLineReadV2(ApiModelV2):
    """A line on an order."""

    id: str = Field(description="Line identifier, unique within the order.")
    product_id: str = Field(serialization_alias="productId", description="Product ordered.")
    sku: str = Field(description="SKU at the time of ordering.")
    quantity: int = Field(description="Units ordered.")
    unit_price: Decimal = Field(
        serialization_alias="unitPrice", description="Price per unit when the line was created."
    )
    line_total: Decimal = Field(
        serialization_alias="lineTotal", description="quantity x unitPrice, before tax."
    )

    @field_serializer("unit_price", "line_total")
    def _money_as_string(self, value: Decimal) -> str:
        """Serialise money as a string."""
        return f"{value:.2f}"


class OrderReadV2(ApiModelV2):
    """An order in the v2 representation."""

    id: str = Field(description="Server-assigned identifier.")
    customer_id: str = Field(serialization_alias="customerId", description="Owning customer.")
    status: OrderStatus = Field(description="Current lifecycle state.")
    currency: str = Field(description="ISO 4217 code.")
    lines: list[OrderLineReadV2] = Field(description="Order lines, in creation order.")
    totals: OrderTotals = Field(description="Net, tax and gross. Replaces v1's `total`.")
    created_at: datetime = Field(serialization_alias="createdAt", description="Created (UTC).")
    updated_at: datetime = Field(serialization_alias="updatedAt", description="Updated (UTC).")
    placed_at: datetime | None = Field(
        default=None, serialization_alias="placedAt", description="When placed (UTC)."
    )
    version: int = Field(description="Optimistic-concurrency version.")

    @classmethod
    def from_domain(cls, order: Order) -> Self:
        """Project the domain entity onto the v2 wire model."""
        gross = order.total
        net = (gross / (Decimal("1") + TAX_RATE)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        return cls(
            id=order.id,
            customer_id=order.customer_id,
            status=order.status,
            currency=order.currency,
            lines=[
                OrderLineReadV2(
                    id=line.id,
                    product_id=line.product_id,
                    sku=line.sku,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                    line_total=line.line_total,
                )
                for line in order.lines
            ],
            totals=OrderTotals(net=net, tax=gross - net, gross=gross),
            created_at=order.created_at,
            updated_at=order.updated_at,
            placed_at=order.placed_at,
            version=order.version,
        )

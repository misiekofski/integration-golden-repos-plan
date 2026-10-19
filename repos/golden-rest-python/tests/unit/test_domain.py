"""Domain rules, tested without a web server or a database.

This file should be the fastest and the longest-lived in the repo: the rules here
are the ones that survive a rewrite of the transport.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from integration_platform.errors import Conflict, ValidationFailed
from orders_api.domain.models import Customer, Order, OrderStatus, Product


class TestCustomer:
    def test_email_is_normalised(self):
        customer = Customer.create(email="  Ada@Example.COM ", display_name="Ada")
        assert customer.email == "ada@example.com"

    @pytest.mark.parametrize("bad", ["", "no-at-sign", "@leading", "trailing@"])
    def test_rejects_malformed_email(self, bad):
        with pytest.raises(ValidationFailed):
            Customer.create(email=bad, display_name="Ada")

    def test_rename_bumps_version(self, a_customer):
        renamed = a_customer.rename("Grace B. Hopper")
        assert renamed.version == a_customer.version + 1
        assert renamed.display_name == "Grace B. Hopper"
        # The original is untouched: entities are frozen, so a failed write cannot
        # leave a half-mutated object behind.
        assert a_customer.display_name == "Grace Hopper"


class TestProduct:
    def test_sku_is_upper_cased(self):
        assert Product.create(sku="widget-1", name="W", unit_price=Decimal("1")).sku == "WIDGET-1"

    def test_price_is_quantised_half_up(self):
        product = Product.create(sku="A", name="A", unit_price=Decimal("1.005"))
        assert product.unit_price == Decimal("1.01")

    def test_rejects_negative_price(self):
        with pytest.raises(ValidationFailed):
            Product.create(sku="A", name="A", unit_price=Decimal("-0.01"))


class TestOrderLines:
    def test_line_total_is_quantity_times_price(self, a_product):
        order = Order.create(customer_id="c1").add_line(a_product, 3)
        assert order.lines[0].line_total == Decimal("59.97")
        assert order.total == Decimal("59.97")

    def test_adding_the_same_product_merges_rather_than_duplicating(self, a_product):
        order = Order.create(customer_id="c1").add_line(a_product, 2).add_line(a_product, 3)
        assert len(order.lines) == 1
        assert order.lines[0].quantity == 5

    def test_price_is_captured_at_line_creation(self, a_product):
        """An order is a historical record; repricing the catalogue must not alter it."""
        order = Order.create(customer_id="c1").add_line(a_product, 1)
        repriced = Product.create(sku=a_product.sku, name=a_product.name, unit_price=Decimal("99"))
        assert repriced.unit_price == Decimal("99.00")
        assert order.lines[0].unit_price == Decimal("19.99")

    def test_inactive_product_cannot_be_ordered(self, a_product):
        with pytest.raises(Conflict):
            Order.create(customer_id="c1").add_line(a_product.deactivate(), 1)

    def test_rejects_zero_quantity(self, a_product):
        with pytest.raises(ValidationFailed):
            Order.create(customer_id="c1").add_line(a_product, 0)

    def test_removing_an_unknown_line_is_an_error(self, a_product):
        order = Order.create(customer_id="c1").add_line(a_product, 1)
        with pytest.raises(ValidationFailed):
            order.remove_line("not-a-line")


class TestOrderLifecycle:
    def test_currency_must_be_iso4217(self):
        with pytest.raises(ValidationFailed):
            Order.create(customer_id="c1", currency="EURO")

    def test_empty_order_cannot_be_placed(self):
        with pytest.raises(Conflict, match="at least one line"):
            Order.create(customer_id="c1").transition_to(OrderStatus.PLACED)

    def test_placing_sets_placed_at(self, a_product):
        order = Order.create(customer_id="c1").add_line(a_product, 1)
        placed = order.transition_to(OrderStatus.PLACED)
        assert placed.status is OrderStatus.PLACED
        assert placed.placed_at is not None

    @pytest.mark.parametrize(
        ("start", "target"),
        [
            (OrderStatus.FULFILLED, OrderStatus.PLACED),
            (OrderStatus.CANCELLED, OrderStatus.PLACED),
            (OrderStatus.DRAFT, OrderStatus.FULFILLED),
        ],
    )
    def test_illegal_transitions_are_rejected(self, a_product, start, target):
        order = Order.create(customer_id="c1").add_line(a_product, 1)
        if start is not OrderStatus.DRAFT:
            order = order.transition_to(OrderStatus.PLACED)
            if start is not OrderStatus.PLACED:
                order = order.transition_to(start)
        with pytest.raises(Conflict):
            order.transition_to(target)

    def test_placed_order_cannot_be_edited(self, a_product):
        order = Order.create(customer_id="c1").add_line(a_product, 1)
        placed = order.transition_to(OrderStatus.PLACED)
        with pytest.raises(Conflict, match="no longer be edited"):
            placed.add_line(a_product, 1)

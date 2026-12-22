"""Stretch: ready to ship → SAP delivery → carrier booked → Parsable. A first, naive version.

Run it (python flow.py run shipments) and look at carrier_wrong / carrier_missing / poison.
Then fix it. The rules are in lab8-reliable-intake.md, Part E.
"""

from __future__ import annotations


def handle(message: dict[str, object], ctx: object) -> None:
    """Dispatch one message from the shipments queue."""
    body = dict(message["body"])  # type: ignore[call-overload]
    order = str(body["order"])
    if body["kind"] == "ready":
        delivery = ctx.sap.post({"key": order, "plant": body["plantCode"]})  # type: ignore[attr-defined]
        ctx.ledger.update(order, state="sent_to_sap", delivery=delivery)  # type: ignore[attr-defined]
        ctx.parsable.update(order, status="sent_to_sap", delivery=delivery)  # type: ignore[attr-defined]
    else:
        ctx.ledger.update(order, carrier=body["carrier"])  # type: ignore[attr-defined]
        ctx.parsable.update(order, status="carrier_booked", carrier=body["carrier"])  # type: ignore[attr-defined]


def reconcile(ctx: object, ready_in_parsable: list[str]) -> None:
    """Runs every 15 simulated minutes with the orders Parsable shows as ready to ship. TODO."""

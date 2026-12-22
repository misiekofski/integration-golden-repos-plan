"""Stretch: ready to ship → SAP delivery → carrier booked → Parsable. Order matters.

The same logic a Durable orchestration per shipment gives you (v3-architecture-options §6),
written as a state machine on the ledger so it runs without the Durable runtime.
"""

from __future__ import annotations

from flowlab_api import RetryLater, SapUnavailable

PARK_SECONDS = 60
MAX_PARKED = 60  # one hour of waiting for our own SAP posting, then poison + alert


def handle(message: dict[str, object], ctx: object) -> None:
    """Dispatch one message from the shipments queue."""
    body = dict(message["body"])  # type: ignore[call-overload]
    if body["kind"] == "ready":
        _ready_to_ship(body, ctx)
    else:
        _carrier_booked(body, ctx)


def _ready_to_ship(body: dict[str, object], ctx: object) -> None:
    order = str(body["order"])
    row = ctx.ledger.get(order)  # type: ignore[attr-defined]
    if row and row.get("state") != "new":
        return  # duplicate webhook or reconciliation found it again: already handled
    ctx.ledger.insert_if_absent(order, {"state": "new", "revision": 0})  # type: ignore[attr-defined]
    try:
        delivery = ctx.sap.post({"key": order, "plant": body["plantCode"]})  # type: ignore[attr-defined]
    except SapUnavailable:
        raise RetryLater(60, body) from None
    ctx.ledger.update(order, state="sent_to_sap", delivery=delivery)  # type: ignore[attr-defined]
    ctx.parsable.update(order, status="sent_to_sap", delivery=delivery)  # type: ignore[attr-defined]


def _carrier_booked(body: dict[str, object], ctx: object) -> None:
    order = str(body["order"])
    row = ctx.ledger.get(order)  # type: ignore[attr-defined]
    if not row or row.get("state") == "new":
        parked = int(body.get("parked", 0))
        if parked >= MAX_PARKED:
            raise RuntimeError(f"carrier for unknown shipment {order}")  # → poison, alert
        raise RetryLater(PARK_SECONDS, {**body, "parked": parked + 1})
    if int(body["revision"]) <= int(row.get("revision", 0)):
        ctx.log("stale or duplicate carrier event ignored", order=order)  # type: ignore[attr-defined]
        return
    ctx.ledger.update(
        order, state="carrier_booked", revision=body["revision"], carrier=body["carrier"]
    )  # type: ignore[attr-defined]
    ctx.parsable.update(order, status="carrier_booked", carrier=body["carrier"])  # type: ignore[attr-defined]


def reconcile(ctx: object, ready_in_parsable: list[str]) -> None:
    """Hourly safety net: every 'ready to ship' item in Parsable must have a shipment."""
    for order in ready_in_parsable:
        if ctx.ledger.get(order) is None:  # type: ignore[attr-defined]
            ctx.log("reconciliation: missing shipment, starting it", order=order)  # type: ignore[attr-defined]
            # Real life: read the item (plant etc.) from the Parsable API first.
            ctx.queue.send({"kind": "ready", "order": order, "plantCode": "UNKNOWN"})  # type: ignore[attr-defined]

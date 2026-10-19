"""``/v2/orders`` -- the migration story, made concrete.

Doc 02 asks for a ``/v2`` stub "so the migration story is concrete rather than
theoretical". This is that stub, and it is deliberately tiny: one operation, one
breaking change relative to v1, and a documented migration.

**The breaking change**: v1's ``OrderRead.total`` is a string of the gross total.
v2 replaces it with a ``totals`` object (``net``, ``tax``, ``gross``), because
tax-exclusive pricing could not be added to v1 without breaking every consumer that
reads ``total``. That is the honest reason a major version exists -- not "it felt
like time for a v2".

What this demonstrates in the lab:

* v1 keeps working, unchanged, and is not deprecated the day v2 ships.
* The two versions share the domain and the repositories; only ``schemas/`` and the
  router differ. If a v2 needs a second copy of the business rules, the versioning
  boundary is in the wrong place.
* ``oasdiff`` sees v2's paths as *additions*, so shipping it does not trip the
  breaking-change gate. Changing v1's ``total`` in place would, and the lab does
  exactly that on purpose to watch CI go red.
"""

from __future__ import annotations

from fastapi import APIRouter

from integration_platform.errors import NotFound
from orders_api.api.deps import OrdersDep, RequireRead
from orders_api.api.v1.orders import OrderId
from orders_api.errors import PROBLEM_RESPONSES
from orders_api.schemas.v2 import OrderReadV2

router = APIRouter(prefix="/orders", tags=["orders (v2)"])


@router.get(
    "/{order_id}",
    operation_id="getOrderV2",
    summary="Get an order (v2)",
    description=(
        "As `getOrder`, but the single `total` string is replaced by a `totals` "
        "object with `net`, `tax` and `gross`. Migrating from v1: read "
        "`totals.gross` where you read `total`."
    ),
    response_model=OrderReadV2,
    responses=PROBLEM_RESPONSES,
)
async def get_order_v2(
    _principal: RequireRead,
    orders: OrdersDep,
    order_id: OrderId,
) -> OrderReadV2:
    """Return one order in the v2 representation."""
    order = await orders.get(order_id)
    if order is None:
        raise NotFound(f"No order with id {order_id}")
    return OrderReadV2.from_domain(order)

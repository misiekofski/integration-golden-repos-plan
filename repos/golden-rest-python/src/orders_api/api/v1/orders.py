"""``/v1/orders`` -- the richest router: filtering, sorting, pagination, async export.

Two things here are worth more attention than the rest of the repo.

**The filter set is an allowlist, not a grammar.** ``status``, ``customerId``,
``createdAfter``, ``createdBefore``, ``sort``. That is all, and adding one is a
deliberate act with a contract change attached. A generic ``?filter=`` language
would be less code today and would cost you cacheability, index planning, a usable
security review, and any hope of versioning the thing. Module 1 should argue about
this for ten minutes.

**``POST /orders/{id}/exports`` is the async-callback pattern** with code attached:
202, a ``Location`` pointing at a status resource, and a signed webhook on
completion. Module 1's synchronous-versus-asynchronous discussion runs against this
endpoint rather than against a diagram.
"""

from __future__ import annotations

from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Path, Query, Response, status

from integration_platform.errors import NotFound, ValidationFailed
from integration_platform.pagination import Page, build_page
from orders_api.api.deps import (
    CursorCodecDep,
    CustomersDep,
    OrdersDep,
    PageParamsDep,
    ProductsDep,
    RequireRead,
    RequireWrite,
    SettingsDep,
    decode_after,
    sort_key,
)
from orders_api.domain.models import Order, OrderStatus
from orders_api.errors import PROBLEM_RESPONSES
from orders_api.exports import ExportService, get_export_service
from orders_api.repositories.ports import SortDirection
from orders_api.schemas.v1 import (
    ExportCreate,
    ExportRead,
    OrderCreate,
    OrderLineCreate,
    OrderRead,
    OrderStatusUpdate,
)

router = APIRouter(prefix="/orders", tags=["orders"])

OrderId = Annotated[str, Path(description="Order identifier.", min_length=1, max_length=36)]

SortField = Literal["createdAt", "-createdAt"]


@router.get(
    "",
    operation_id="listOrders",
    summary="List orders",
    description=(
        "Returns a page of orders. Filters are combined with AND. Every supported "
        "filter is listed below -- there is no general query language, deliberately."
    ),
    response_model=Page[OrderRead],
    responses=PROBLEM_RESPONSES,
)
async def list_orders(
    _principal: RequireRead,
    orders: OrdersDep,
    params: PageParamsDep,
    codec: CursorCodecDep,
    status_filter: Annotated[
        OrderStatus | None,
        Query(alias="status", description="Only orders in this lifecycle state."),
    ] = None,
    customer_id: Annotated[
        str | None,
        Query(alias="customerId", description="Only orders belonging to this customer."),
    ] = None,
    created_after: Annotated[
        datetime | None,
        Query(
            alias="createdAfter",
            description="Only orders created strictly after this instant (RFC 3339).",
        ),
    ] = None,
    created_before: Annotated[
        datetime | None,
        Query(
            alias="createdBefore",
            description="Only orders created strictly before this instant (RFC 3339).",
        ),
    ] = None,
    sort: Annotated[
        SortField,
        Query(
            description=(
                "Sort order. `createdAt` oldest first, `-createdAt` newest first. "
                "The sort must not change while paging through a cursor; the cursor "
                "carries the direction and a mismatch is rejected."
            )
        ),
    ] = "createdAt",
) -> Page[OrderRead]:
    """Return a page of orders matching the allowlisted filters."""
    if created_after and created_before and created_after >= created_before:
        raise ValidationFailed("createdAfter must be earlier than createdBefore")

    requested_direction: SortDirection = "desc" if sort.startswith("-") else "asc"
    after, direction = decode_after(params, codec)
    if params.cursor is not None and direction != requested_direction:
        raise ValidationFailed(
            "The sort order cannot change while paging. Drop the cursor to re-sort."
        )

    rows = await orders.list_page(
        limit=params.limit + 1,
        after=after,
        offset=params.offset,
        customer_id=customer_id,
        status=status_filter,
        created_after=created_after,
        created_before=created_before,
        direction=requested_direction,
    )
    total = (
        await orders.count(
            customer_id=customer_id,
            status=status_filter,
            created_after=created_after,
            created_before=created_before,
        )
        if params.offset is not None
        else None
    )
    page = build_page(rows, params=params, codec=codec, sort_key=sort_key, total_count=total)
    return Page[OrderRead].of(
        [OrderRead.from_domain(row) for row in page.items],
        limit=page.page_info.limit,
        next_cursor=page.page_info.next_cursor,
        total_count=page.page_info.total_count,
    )


@router.post(
    "",
    operation_id="createOrder",
    summary="Create a draft order",
    status_code=status.HTTP_201_CREATED,
    response_model=OrderRead,
    responses=PROBLEM_RESPONSES,
)
async def create_order(
    _principal: RequireWrite,
    orders: OrdersDep,
    customers: CustomersDep,
    settings: SettingsDep,
    body: OrderCreate,
    response: Response,
) -> OrderRead:
    """Open an empty draft order for an existing customer."""
    if await customers.get(body.customer_id) is None:
        raise ValidationFailed(f"No customer with id {body.customer_id}")
    order = Order.create(customer_id=body.customer_id, currency=body.currency)
    stored = await orders.add(order)
    response.headers["Location"] = f"{settings.public_base_url}/v1/orders/{stored.id}"
    response.headers["ETag"] = f'"{stored.version}"'
    return OrderRead.from_domain(stored)


@router.get(
    "/{order_id}",
    operation_id="getOrder",
    summary="Get an order",
    response_model=OrderRead,
    responses=PROBLEM_RESPONSES,
)
async def get_order(
    _principal: RequireRead,
    orders: OrdersDep,
    order_id: OrderId,
    response: Response,
) -> OrderRead:
    """Return one order with its lines."""
    order = await orders.get(order_id)
    if order is None:
        raise NotFound(f"No order with id {order_id}")
    response.headers["ETag"] = f'"{order.version}"'
    return OrderRead.from_domain(order)


@router.post(
    "/{order_id}/lines",
    operation_id="addOrderLine",
    summary="Add a line to a draft order",
    description=(
        "Adds a product to the order. Adding a product that is already on the order "
        "increases its quantity rather than creating a second line. The unit price "
        "is captured now and does not change if the catalogue price does."
    ),
    status_code=status.HTTP_201_CREATED,
    response_model=OrderRead,
    responses=PROBLEM_RESPONSES,
)
async def add_order_line(
    _principal: RequireWrite,
    orders: OrdersDep,
    products: ProductsDep,
    order_id: OrderId,
    body: OrderLineCreate,
    response: Response,
) -> OrderRead:
    """Add or merge a line on a draft order."""
    order = await orders.get(order_id)
    if order is None:
        raise NotFound(f"No order with id {order_id}")
    product = await products.get(body.product_id)
    if product is None:
        raise ValidationFailed(f"No product with id {body.product_id}")
    updated = await orders.update(order.add_line(product, body.quantity))
    response.headers["ETag"] = f'"{updated.version}"'
    return OrderRead.from_domain(updated)


@router.delete(
    "/{order_id}/lines/{line_id}",
    operation_id="removeOrderLine",
    summary="Remove a line from a draft order",
    response_model=OrderRead,
    responses=PROBLEM_RESPONSES,
)
async def remove_order_line(
    _principal: RequireWrite,
    orders: OrdersDep,
    order_id: OrderId,
    line_id: Annotated[str, Path(description="Line identifier.", min_length=1, max_length=36)],
    response: Response,
) -> OrderRead:
    """Remove a line from a draft order."""
    order = await orders.get(order_id)
    if order is None:
        raise NotFound(f"No order with id {order_id}")
    updated = await orders.update(order.remove_line(line_id))
    response.headers["ETag"] = f'"{updated.version}"'
    return OrderRead.from_domain(updated)


@router.put(
    "/{order_id}/status",
    operation_id="updateOrderStatus",
    summary="Move an order through its lifecycle",
    description=(
        "Legal transitions: DRAFT to PLACED or CANCELLED; PLACED to FULFILLED or "
        "CANCELLED. An illegal transition returns 409 naming the current and "
        "requested states. Placing an order with no lines returns 409."
    ),
    response_model=OrderRead,
    responses=PROBLEM_RESPONSES,
)
async def update_order_status(
    _principal: RequireWrite,
    orders: OrdersDep,
    order_id: OrderId,
    body: OrderStatusUpdate,
    response: Response,
) -> OrderRead:
    """Transition an order."""
    order = await orders.get(order_id)
    if order is None:
        raise NotFound(f"No order with id {order_id}")
    updated = await orders.update(order.transition_to(body.status))
    response.headers["ETag"] = f'"{updated.version}"'
    return OrderRead.from_domain(updated)


# ------------------------------------------------- the asynchronous-callback pattern


@router.post(
    "/{order_id}/exports",
    operation_id="createOrderExport",
    summary="Request an order export (asynchronous)",
    description=(
        "Starts an export and returns **202 Accepted** immediately with a `Location` "
        "header pointing at the status resource. Poll that, or register a webhook "
        "and be told. This is the asynchronous half of Module 1's synchronous-"
        "versus-asynchronous discussion, and it is here so that discussion has code "
        "attached to it."
    ),
    status_code=status.HTTP_202_ACCEPTED,
    response_model=ExportRead,
    responses=PROBLEM_RESPONSES,
)
async def create_order_export(
    _principal: RequireWrite,
    orders: OrdersDep,
    settings: SettingsDep,
    background: BackgroundTasks,
    order_id: OrderId,
    body: ExportCreate,
    response: Response,
) -> ExportRead:
    """Accept an export request and run it out of band.

    ``BackgroundTasks`` is the right scale for a template and the wrong scale for
    production: it dies with the worker. ``docs/adr/0004-async-exports.md`` records
    what to replace it with (a Service Bus queue and a queue-triggered Function) and
    why that is out of scope for the golden repo.
    """
    order = await orders.get(order_id)
    if order is None:
        raise NotFound(f"No order with id {order_id}")
    if body.callback_url and not body.callback_url.startswith("https://"):
        raise ValidationFailed("callbackUrl must be an HTTPS URL")

    exports: ExportService = get_export_service()
    job = exports.accept(order_id=order_id, export_format=body.format)
    background.add_task(exports.run, job_id=job.id, order=order, callback_url=body.callback_url)

    location = f"{settings.public_base_url}/v1/orders/{order_id}/exports/{job.id}"
    response.headers["Location"] = location
    # Tell a polling client how long to wait, so it does not hammer us at 10 Hz.
    response.headers["Retry-After"] = "2"
    return job.to_schema()


@router.get(
    "/{order_id}/exports/{export_id}",
    operation_id="getOrderExport",
    summary="Get the status of an export",
    response_model=ExportRead,
    responses=PROBLEM_RESPONSES,
)
async def get_order_export(
    _principal: RequireRead,
    order_id: OrderId,
    export_id: Annotated[str, Path(description="Export job identifier.", max_length=36)],
) -> ExportRead:
    """Return the status of an export job."""
    job = get_export_service().get(export_id)
    if job is None or job.order_id != order_id:
        raise NotFound(f"No export {export_id} for order {order_id}")
    return job.to_schema()

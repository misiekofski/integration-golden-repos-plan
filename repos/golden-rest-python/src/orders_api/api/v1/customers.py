"""``/v1/customers``.

The simplest router in the repo, and therefore the one to read first: it shows the
shape every other operation follows -- explicit ``operationId``, explicit response
model, explicit error responses, scope dependency, cursor pagination through
``deps``.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Header, Path, Response, status

from integration_platform.errors import NotFound, PreconditionFailed
from integration_platform.pagination import Page, build_page
from orders_api.api.deps import (
    CursorCodecDep,
    CustomersDep,
    PageParamsDep,
    RequireRead,
    RequireWrite,
    SettingsDep,
    decode_after,
    sort_key,
)
from orders_api.domain.models import Customer
from orders_api.errors import PROBLEM_RESPONSES
from orders_api.schemas.v1 import CustomerCreate, CustomerRead, CustomerUpdate

router = APIRouter(prefix="/customers", tags=["customers"])

CustomerId = Annotated[str, Path(description="Customer identifier.", min_length=1, max_length=36)]


@router.get(
    "",
    operation_id="listCustomers",
    summary="List customers",
    description="Returns a page of customers ordered by creation time, oldest first.",
    response_model=Page[CustomerRead],
    responses=PROBLEM_RESPONSES,
)
async def list_customers(
    _principal: RequireRead,
    customers: CustomersDep,
    params: PageParamsDep,
    codec: CursorCodecDep,
) -> Page[CustomerRead]:
    """Return a page of customers."""
    after, direction = decode_after(params, codec)
    # limit + 1: the extra row is how we know a next page exists without COUNT(*).
    rows = await customers.list_page(
        limit=params.limit + 1, after=after, offset=params.offset, direction=direction
    )
    total = await customers.count() if params.offset is not None else None
    page = build_page(rows, params=params, codec=codec, sort_key=sort_key, total_count=total)
    return Page[CustomerRead].of(
        [CustomerRead.from_domain(row) for row in page.items],
        limit=page.page_info.limit,
        next_cursor=page.page_info.next_cursor,
        total_count=page.page_info.total_count,
    )


@router.post(
    "",
    operation_id="createCustomer",
    summary="Create a customer",
    status_code=status.HTTP_201_CREATED,
    response_model=CustomerRead,
    responses=PROBLEM_RESPONSES,
)
async def create_customer(
    _principal: RequireWrite,
    customers: CustomersDep,
    settings: SettingsDep,
    body: CustomerCreate,
    response: Response,
) -> CustomerRead:
    """Create a customer and return it with a ``Location`` header."""
    customer = Customer.create(email=body.email, display_name=body.display_name)
    stored = await customers.add(customer)
    response.headers["Location"] = f"{settings.public_base_url}/v1/customers/{stored.id}"
    response.headers["ETag"] = f'"{stored.version}"'
    return CustomerRead.from_domain(stored)


@router.get(
    "/{customer_id}",
    operation_id="getCustomer",
    summary="Get a customer",
    response_model=CustomerRead,
    responses=PROBLEM_RESPONSES,
)
async def get_customer(
    _principal: RequireRead,
    customers: CustomersDep,
    customer_id: CustomerId,
    response: Response,
) -> CustomerRead:
    """Return one customer."""
    customer = await customers.get(customer_id)
    if customer is None:
        raise NotFound(f"No customer with id {customer_id}")
    response.headers["ETag"] = f'"{customer.version}"'
    return CustomerRead.from_domain(customer)


@router.patch(
    "/{customer_id}",
    operation_id="updateCustomer",
    summary="Update a customer",
    description=(
        "Updates the display name. Send the customer's current `version` as a "
        "quoted `If-Match` header; the update is rejected with 412 if it has "
        "changed since you read it."
    ),
    response_model=CustomerRead,
    responses=PROBLEM_RESPONSES,
)
async def update_customer(
    _principal: RequireWrite,
    customers: CustomersDep,
    customer_id: CustomerId,
    body: CustomerUpdate,
    response: Response,
    if_match: Annotated[
        str | None,
        Header(
            alias="If-Match",
            description='The customer\'s current version, quoted, e.g. `"3"`.',
        ),
    ] = None,
) -> CustomerRead:
    """Rename a customer under an optimistic lock."""
    customer = await customers.get(customer_id)
    if customer is None:
        raise NotFound(f"No customer with id {customer_id}")
    if if_match is not None and if_match.strip('"') != str(customer.version):
        raise PreconditionFailed("The customer has changed since you read it; re-read and retry.")
    updated = await customers.update(customer.rename(body.display_name))
    response.headers["ETag"] = f'"{updated.version}"'
    return CustomerRead.from_domain(updated)

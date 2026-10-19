"""``/v1/products``.

This is the resource the Module 1 lab asks participants to build. On ``main`` it is
complete and is the worked answer; on the ``lab/module-1`` branch the handlers are
stubbed, the tests are present and failing, and the OpenAPI fragment is theirs to
design first. See doc 07.

It also carries the repo's one *deprecated* operation -- ``getProductBySku`` -- so
that the deprecation machinery (``Deprecation`` / ``Sunset`` headers,
``contracts/deprecations.yaml``, the CI gate that ties them together) has something
real to act on rather than being described in a slide.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Path, Query, Response, status

from integration_platform.errors import NotFound
from integration_platform.pagination import Page, build_page
from orders_api.api.deps import (
    CursorCodecDep,
    PageParamsDep,
    ProductsDep,
    RequireRead,
    RequireWrite,
    SettingsDep,
    decode_after,
    sort_key,
)
from orders_api.deprecation import deprecated_operation
from orders_api.domain.models import Product
from orders_api.errors import PROBLEM_RESPONSES
from orders_api.schemas.v1 import ProductCreate, ProductRead

router = APIRouter(prefix="/products", tags=["products"])

ProductId = Annotated[str, Path(description="Product identifier.", min_length=1, max_length=36)]


@router.get(
    "",
    operation_id="listProducts",
    summary="List products",
    description="Returns a page of products, optionally filtered to active ones only.",
    response_model=Page[ProductRead],
    responses=PROBLEM_RESPONSES,
)
async def list_products(
    _principal: RequireRead,
    products: ProductsDep,
    params: PageParamsDep,
    codec: CursorCodecDep,
    active: Annotated[
        bool | None,
        Query(description="Filter by availability. Omit for all products."),
    ] = None,
) -> Page[ProductRead]:
    """Return a page of products."""
    after, direction = decode_after(params, codec)
    rows = await products.list_page(
        limit=params.limit + 1,
        after=after,
        offset=params.offset,
        active=active,
        direction=direction,
    )
    total = await products.count(active=active) if params.offset is not None else None
    page = build_page(rows, params=params, codec=codec, sort_key=sort_key, total_count=total)
    return Page[ProductRead].of(
        [ProductRead.from_domain(row) for row in page.items],
        limit=page.page_info.limit,
        next_cursor=page.page_info.next_cursor,
        total_count=page.page_info.total_count,
    )


@router.post(
    "",
    operation_id="createProduct",
    summary="Create a product",
    status_code=status.HTTP_201_CREATED,
    response_model=ProductRead,
    responses=PROBLEM_RESPONSES,
)
async def create_product(
    _principal: RequireWrite,
    products: ProductsDep,
    settings: SettingsDep,
    body: ProductCreate,
    response: Response,
) -> ProductRead:
    """Create a product."""
    product = Product.create(sku=body.sku, name=body.name, unit_price=body.unit_price)
    stored = await products.add(product)
    response.headers["Location"] = f"{settings.public_base_url}/v1/products/{stored.id}"
    response.headers["ETag"] = f'"{stored.version}"'
    return ProductRead.from_domain(stored)


@router.get(
    "/{product_id}",
    operation_id="getProduct",
    summary="Get a product",
    response_model=ProductRead,
    responses=PROBLEM_RESPONSES,
)
async def get_product(
    _principal: RequireRead,
    products: ProductsDep,
    product_id: ProductId,
    response: Response,
) -> ProductRead:
    """Return one product."""
    product = await products.get(product_id)
    if product is None:
        raise NotFound(f"No product with id {product_id}")
    response.headers["ETag"] = f'"{product.version}"'
    return ProductRead.from_domain(product)


@router.delete(
    "/{product_id}",
    operation_id="deactivateProduct",
    summary="Deactivate a product",
    description=(
        "Marks the product unavailable for new orders. Existing orders keep their "
        "lines and their captured prices; products are never hard-deleted, because "
        "an order line references one."
    ),
    status_code=status.HTTP_204_NO_CONTENT,
    responses=PROBLEM_RESPONSES,
)
async def deactivate_product(
    _principal: RequireWrite,
    products: ProductsDep,
    product_id: ProductId,
) -> Response:
    """Soft-delete a product."""
    product = await products.get(product_id)
    if product is None:
        raise NotFound(f"No product with id {product_id}")
    await products.update(product.deactivate())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get(
    "/by-sku/{sku}",
    operation_id="getProductBySku",
    summary="Get a product by SKU (deprecated)",
    description=(
        "**Deprecated.** Use `listProducts` with a `sku` filter instead. This "
        "operation is scheduled for removal; see `contracts/deprecations.yaml` for "
        "the sunset date and the replacement."
    ),
    deprecated=True,
    response_model=ProductRead,
    responses=PROBLEM_RESPONSES,
)
@deprecated_operation("getProductBySku")
async def get_product_by_sku(
    _principal: RequireRead,
    products: ProductsDep,
    response: Response,
    sku: Annotated[str, Path(description="Stock-keeping unit.", min_length=1, max_length=64)],
) -> ProductRead:
    """Return one product by SKU, emitting RFC 8594 deprecation headers."""
    product = await products.get_by_sku(sku)
    if product is None:
        raise NotFound(f"No product with SKU {sku}")
    response.headers["ETag"] = f'"{product.version}"'
    return ProductRead.from_domain(product)

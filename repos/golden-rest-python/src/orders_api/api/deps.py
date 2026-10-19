"""Request-scoped dependencies: auth, database session, pagination.

Doc 02 names this module as where pagination becomes reusable. A router asks for
``PageParamsDep`` and gets validated, documented query parameters; it asks for
``RequireRead`` and gets an authenticated principal with the scope already checked.

Nothing here reaches into a global except through ``request.app.state``, which is
what makes the whole app constructible from the factory in :mod:`orders_api.main`
with different wiring per test.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime
from typing import Annotated, Any

from fastapi import Depends, Header, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from integration_platform.errors import Unauthenticated
from integration_platform.pagination import (
    DEFAULT_LIMIT,
    MAX_LIMIT,
    CursorCodec,
    KeysetCursor,
    PageParams,
)
from integration_platform.security import Principal, TokenValidator, bearer_token
from orders_api.config import Settings
from orders_api.repositories.ports import (
    CustomerRepository,
    OrderRepository,
    ProductRepository,
    SortDirection,
)
from orders_api.repositories.sql import (
    SqlCustomerRepository,
    SqlOrderRepository,
    SqlProductRepository,
)


def get_settings_dep(request: Request) -> Settings:
    """Return the settings the app was built with."""
    settings: Settings = request.app.state.settings
    return settings


SettingsDep = Annotated[Settings, Depends(get_settings_dep)]


# ------------------------------------------------------------------- database


async def get_session(request: Request) -> AsyncIterator[AsyncSession | None]:
    """Yield a request-scoped session, committing on success and rolling back on error.

    One transaction per request. That is the right default for an API of this shape:
    a handler either completes and its writes are durable, or it raises and nothing
    happened. Handlers never call ``commit`` themselves.

    Yields ``None`` when the service is running on the in-memory repositories.
    """
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        yield None
        return
    async with factory() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        else:
            await session.commit()


SessionDep = Annotated[AsyncSession | None, Depends(get_session)]


def get_customer_repository(request: Request, session: SessionDep) -> CustomerRepository:
    """Return the customer repository bound to this request."""
    if session is None:
        repo: CustomerRepository = request.app.state.customers
        return repo
    return SqlCustomerRepository(session)


def get_product_repository(request: Request, session: SessionDep) -> ProductRepository:
    """Return the product repository bound to this request."""
    if session is None:
        repo: ProductRepository = request.app.state.products
        return repo
    return SqlProductRepository(session)


def get_order_repository(request: Request, session: SessionDep) -> OrderRepository:
    """Return the order repository bound to this request."""
    if session is None:
        repo: OrderRepository = request.app.state.orders
        return repo
    return SqlOrderRepository(session)


CustomersDep = Annotated[CustomerRepository, Depends(get_customer_repository)]
ProductsDep = Annotated[ProductRepository, Depends(get_product_repository)]
OrdersDep = Annotated[OrderRepository, Depends(get_order_repository)]


# ----------------------------------------------------------------------- auth


def get_principal(
    request: Request,
    authorization: Annotated[
        str | None,
        Header(description="`Bearer <token>`. Required unless auth is disabled locally."),
    ] = None,
) -> Principal:
    """Authenticate the caller.

    With ``AUTH_ENABLED=false`` -- local dev only, and the settings model refuses it
    outside local -- this returns a principal holding every scope. That is a
    deliberate, loudly-documented hole for day-one productivity, and
    ``test_auth_cannot_be_disabled_outside_local`` guards it.
    """
    settings: Settings = request.app.state.settings
    if not settings.auth_enabled:
        return Principal(
            subject="local-dev",
            scopes=frozenset({settings.scope_read, settings.scope_write}),
            claims={"iss": "local-dev"},
        )
    validator: TokenValidator | None = getattr(request.app.state, "token_validator", None)
    if validator is None:  # pragma: no cover -- unreachable if the factory ran
        raise Unauthenticated("Authentication is not configured")
    return validator.validate(bearer_token(authorization))


PrincipalDep = Annotated[Principal, Depends(get_principal)]


def require_read(request: Request, principal: PrincipalDep) -> Principal:
    """Require the read scope."""
    principal.require(request.app.state.settings.scope_read)
    return principal


def require_write(request: Request, principal: PrincipalDep) -> Principal:
    """Require the write scope.

    Write implies read elsewhere in the world; it does not here. Scopes are a grant,
    not a hierarchy, and a token that can write but not read is a legitimate thing to
    issue to a one-way ingest job.
    """
    principal.require(request.app.state.settings.scope_write)
    return principal


RequireRead = Annotated[Principal, Depends(require_read)]
RequireWrite = Annotated[Principal, Depends(require_write)]


# ----------------------------------------------------------------- pagination


def get_page_params(
    limit: Annotated[
        int,
        Query(
            ge=1,
            le=MAX_LIMIT,
            description=f"Page size, 1-{MAX_LIMIT}.",
        ),
    ] = DEFAULT_LIMIT,
    cursor: Annotated[
        str | None,
        Query(
            description=(
                "Opaque cursor from the previous response's `pageInfo.nextCursor`. "
                "Preferred over `offset`: stable under concurrent writes and O(1) "
                "at any depth."
            )
        ),
    ] = None,
    offset: Annotated[
        int | None,
        Query(
            ge=0,
            description=(
                "Offset pagination. Convenient for numbered-page UIs; rows shift "
                "under you if the set changes mid-walk, and deep offsets are slow. "
                "Mutually exclusive with `cursor`."
            ),
        ),
    ] = None,
) -> PageParams:
    """Validate and return pagination parameters."""
    return PageParams(limit=limit, cursor=cursor, offset=offset)


PageParamsDep = Annotated[PageParams, Depends(get_page_params)]


def get_cursor_codec(request: Request) -> CursorCodec:
    """Return the app's cursor codec."""
    codec: CursorCodec = request.app.state.cursor_codec
    return codec


CursorCodecDep = Annotated[CursorCodec, Depends(get_cursor_codec)]


def decode_after(
    params: PageParams, codec: CursorCodec
) -> tuple[tuple[datetime, str] | None, SortDirection]:
    """Turn a cursor into the repository's ``after`` key and sort direction.

    Returns ``(None, "asc")`` for the first page. A malformed or forged cursor raises
    ``VALIDATION_FAILED`` from inside the codec.
    """
    if params.cursor is None:
        return None, "asc"
    decoded = KeysetCursor.decode(codec, params.cursor)
    return (
        (datetime.fromisoformat(decoded.last_sort_value), decoded.last_id),
        decoded.direction,
    )


def sort_key(row: Any) -> tuple[str, str]:
    """Return ``(created_at, id)`` for a row, as the cursor builder expects.

    ISO-8601 because the cursor payload is JSON and must round-trip exactly; the
    repositories parse it back with ``datetime.fromisoformat``.
    """
    return row.created_at.isoformat(), row.id

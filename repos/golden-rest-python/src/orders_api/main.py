"""Application factory.

Doc 02: "~40 lines, no logic". It is longer than forty because the wiring is
explicit rather than implicit, but the rule it is really expressing holds -- there
is no business logic in this file, and every dependency is injected rather than
imported at the point of use. That is what lets a test build an app with in-memory
repositories and a stub token validator in two lines.

The ASGI app is the deployable artifact. ``function_app.py`` wraps it for Azure
Functions (decision D2), ``uvicorn`` serves it locally, and the integration tests
drive it in-process via ``httpx.ASGITransport``. Same object in all three.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from integration_platform.observability import CorrelationIdMiddleware, get_logger
from integration_platform.pagination import CursorCodec
from integration_platform.security import TokenValidator
from orders_api.api.methods import install_method_handling
from orders_api.api.v1 import customers, orders, products, webhooks
from orders_api.api.v2 import orders as orders_v2
from orders_api.config import Settings, get_settings
from orders_api.errors import install_error_handlers
from orders_api.exports import ExportService, set_export_service
from orders_api.observability import (
    access_log_middleware,
    configure_observability,
    instrument_app,
)
from orders_api.openapi import customise_openapi
from orders_api.repositories.memory import (
    InMemoryCustomerRepository,
    InMemoryOrderRepository,
    InMemoryProductRepository,
)

log = get_logger(__name__)


def _lifespan(settings: Settings) -> Any:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        """Open and close the resources that outlive a single request."""
        if not settings.use_in_memory_repositories:
            engine = create_async_engine(
                settings.database_url,
                pool_size=settings.database_pool_size,
                echo=settings.database_echo,
                pool_pre_ping=True,
            )
            app.state.engine = engine
            app.state.session_factory = async_sessionmaker(engine, expire_on_commit=False)
        log.info(
            "service_started",
            env=settings.env.value,
            version=settings.service_version,
            persistence="memory" if settings.use_in_memory_repositories else "postgres",
            auth="enabled" if settings.auth_enabled else "DISABLED",
        )
        try:
            yield
        finally:
            opened = getattr(app.state, "engine", None)
            if opened is not None:
                await opened.dispose()
            log.info("service_stopped")

    return lifespan


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build the application.

    Pass ``settings`` to construct a differently-wired app -- that is how the tests
    get in-memory repositories and auth off without touching the environment.
    """
    resolved = settings or get_settings()
    configure_observability(resolved)

    app = FastAPI(
        title="Orders API",
        version=resolved.service_version,
        summary="Design-first REST API for customers, products and orders.",
        description=(
            "Reference implementation for the DBB integration standard. The "
            "contract in `contracts/openapi.yaml` is generated from this service "
            "and is the reviewed artifact -- if the two disagree, CI fails."
        ),
        lifespan=_lifespan(resolved),
        # Docs are served, but the generated spec is not the contract: the committed
        # file is. See scripts/export_openapi.py and CI gate 4.
        docs_url="/docs",
        openapi_url="/openapi.json",
        default_response_class=JSONResponse,
    )

    app.state.settings = resolved
    app.state.cursor_codec = CursorCodec.from_secret(resolved.cursor_secret)
    app.state.customers = InMemoryCustomerRepository()
    app.state.products = InMemoryProductRepository()
    app.state.orders = InMemoryOrderRepository()

    set_export_service(
        ExportService(
            timeout_seconds=resolved.webhook_timeout_seconds,
            max_attempts=resolved.webhook_max_attempts,
        )
    )

    if resolved.auth_enabled:
        app.state.token_validator = TokenValidator(
            issuer=resolved.auth_issuer,
            audience=resolved.auth_audience,
            jwks_url=resolved.auth_jwks_url,
        )

    # Correlation first so every later middleware, handler and log line has the ID.
    app.add_middleware(CorrelationIdMiddleware)
    app.middleware("http")(access_log_middleware)

    install_error_handlers(app)

    # One list, used twice: to mount the routers and to build the method index that
    # produces correct Allow headers. Adding a router here does both.
    mounted = [
        (customers.router, "/v1"),
        (products.router, "/v1"),
        (orders.router, "/v1"),
        (webhooks.router, "/v1"),
        (orders_v2.router, "/v2"),
    ]
    for router, prefix in mounted:
        app.include_router(router, prefix=prefix)

    # Outside routing, so it sees the 405 Starlette produced and can repair its
    # Allow header before the error handler renders the body. See api/methods.py.
    install_method_handling(app, mounted)

    @app.get(
        "/health",
        operation_id="getHealth",
        summary="Liveness probe",
        tags=["operations"],
        include_in_schema=False,
    )
    async def health() -> dict[str, str]:
        """Return liveness. Deliberately does not touch the database.

        A liveness probe that checks dependencies restarts a healthy service when
        its database blips, which turns a brief outage into a long one. Readiness
        is the probe that checks dependencies.
        """
        return {"status": "ok", "version": resolved.service_version}

    customise_openapi(app, resolved)
    instrument_app(app)
    return app


#: There is deliberately **no** module-level ``app``.
#:
#: An app built at import time reads the environment at import time, which means a
#: test that merely imports this module needs a fully-configured environment, and
#: the usual workaround is to make the config permissive. Serve it as a factory
#: instead -- ``uvicorn orders_api.main:create_app --factory`` -- and the only code
#: that constructs an app is code that meant to.

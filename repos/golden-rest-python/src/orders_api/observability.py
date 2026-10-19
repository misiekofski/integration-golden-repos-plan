"""Service-level observability wiring.

The mechanics live in :mod:`integration_platform.observability` so the GraphQL and
ETL repos get the identical behaviour. This module is the service's half: what to
instrument, and the RED metrics middleware.

The auto-instrumentation imports are optional. A participant running ``make dev``
has them; a bare ``pytest tests/unit`` does not need them, and the service must not
fail to start because a telemetry extra is missing.
"""

from __future__ import annotations

import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response

from integration_platform.observability import (
    annotate_span,
    configure_logging,
    configure_tracing,
    get_logger,
)
from orders_api.config import Settings

log = get_logger(__name__)


def configure_observability(settings: Settings) -> None:
    """Configure logging and tracing from settings. Called once, by the app factory."""
    configure_logging(
        service=settings.service_name,
        env=settings.env.value,
        level=settings.log_level,
        json_output=settings.log_json,
    )
    configure_tracing(
        service=settings.service_name,
        env=settings.env.value,
        version=settings.service_version,
        otlp_endpoint=settings.otlp_endpoint,
    )


def instrument_app(app: FastAPI) -> None:
    """Attach OpenTelemetry auto-instrumentation if the extras are installed."""
    try:
        from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
        from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    except ImportError:
        log.debug("auto_instrumentation_unavailable")
        return
    FastAPIInstrumentor.instrument_app(app, excluded_urls="health,healthz,metrics")
    HTTPXClientInstrumentor().instrument()


async def access_log_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Emit one structured line per request: the R, E and D of RED.

    Deliberately logs the route *template* (``/v1/orders/{order_id}``) rather than
    the concrete path. Logging the concrete path makes every order its own metric
    series, which is how a monitoring bill becomes a surprise.
    """
    started = time.perf_counter()
    response = await call_next(request)
    duration_ms = (time.perf_counter() - started) * 1000

    route = request.scope.get("route")
    template = getattr(route, "path", request.url.path)

    annotate_span(http_route=template)
    log.info(
        "http_request",
        method=request.method,
        route=template,
        status=response.status_code,
        duration_ms=round(duration_ms, 2),
    )
    response.headers["Server-Timing"] = f"app;dur={duration_ms:.1f}"
    return response

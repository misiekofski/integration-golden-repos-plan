"""Correlation IDs, structured logs, and traces that survive protocol hops.

Doc 01 section 5. The property that matters: one trace, clicked once, runs from an
HTTP POST through the GraphQL read model into the pipeline run that processed the
record. W3C ``traceparent`` is the transport; ``X-Correlation-Id`` is the human-
and legacy-friendly alias, accepted on the way in and always returned.

The carrier helpers (:func:`inject_context`, :func:`extract_context`) are what make
the ETL hop work: blob metadata and queue message properties are just dicts.
"""

from __future__ import annotations

import logging
import re
import uuid
from collections.abc import Awaitable, Callable, Iterator, MutableMapping
from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Any

import structlog
from opentelemetry import trace
from opentelemetry.propagate import extract, inject
from opentelemetry.trace import Span

CORRELATION_ID_HEADER = "x-correlation-id"
TRACEPARENT_HEADER = "traceparent"
CORRELATION_ID_ATTRIBUTE = "dbb.correlation_id"

_MAX_CORRELATION_ID_LENGTH = 128
_SAFE_CORRELATION_ID = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")

_correlation_id: ContextVar[str | None] = ContextVar("dbb_correlation_id", default=None)


# --------------------------------------------------------------------------- IDs


def new_correlation_id() -> str:
    """Mint a fresh correlation ID."""
    return uuid.uuid4().hex


def get_correlation_id() -> str | None:
    """Return the correlation ID bound to the current context, if any."""
    return _correlation_id.get()


def set_correlation_id(value: str | None) -> Token[str | None]:
    """Bind ``value`` to the current context, returning the reset token."""
    return _correlation_id.set(value)


def sanitise_correlation_id(raw: str | None) -> str | None:
    """Accept a caller-supplied ID only if it is short and boring.

    An unvalidated inbound header ends up in every log line and in response headers;
    that is a log-injection and header-splitting hole. Reject anything surprising and
    mint our own instead.
    """
    if raw is None:
        return None
    candidate = raw.strip()
    if not candidate or len(candidate) > _MAX_CORRELATION_ID_LENGTH:
        return None
    if not _SAFE_CORRELATION_ID.match(candidate):
        return None
    return candidate


@contextmanager
def correlation_context(value: str | None = None) -> Iterator[str]:
    """Bind a correlation ID for the duration of the block.

    Used by non-HTTP entry points -- a queue consumer, a Dagster asset, a test.
    """
    resolved = sanitise_correlation_id(value) or new_correlation_id()
    token = set_correlation_id(resolved)
    try:
        yield resolved
    finally:
        _correlation_id.reset(token)


# ------------------------------------------------------------------- trace glue


def current_trace_ids() -> tuple[str | None, str | None]:
    """Return ``(trace_id, span_id)`` as hex, or ``(None, None)`` outside a span."""
    span = trace.get_current_span()
    ctx = span.get_span_context()
    if not ctx.is_valid:
        return None, None
    return format(ctx.trace_id, "032x"), format(ctx.span_id, "016x")


def annotate_span(span: Span | None = None, **attributes: Any) -> None:
    """Attach attributes (correlation ID included) to ``span`` or the current one."""
    target = span or trace.get_current_span()
    if not target.get_span_context().is_valid:
        return
    correlation_id = get_correlation_id()
    if correlation_id:
        target.set_attribute(CORRELATION_ID_ATTRIBUTE, correlation_id)
    for key, value in attributes.items():
        target.set_attribute(key, value)


def inject_context(carrier: MutableMapping[str, str]) -> MutableMapping[str, str]:
    """Write ``traceparent`` and the correlation ID into an outbound carrier.

    The carrier is anything dict-shaped: HTTP headers, blob metadata on upload,
    Service Bus application properties. This is half of the ETL hop.
    """
    inject(carrier)
    correlation_id = get_correlation_id()
    if correlation_id:
        carrier[CORRELATION_ID_HEADER] = correlation_id
    return carrier


def extract_context(carrier: MutableMapping[str, str]) -> Any:
    """Read a trace context out of an inbound carrier, for use as a parent context.

    The other half of the ETL hop: when the pipeline picks up a blob, it continues
    the trace that wrote it rather than starting a fresh, disconnected one.
    """
    normalised = {key.lower(): value for key, value in carrier.items()}
    return extract(normalised)


def correlation_id_from_scope(scope: MutableMapping[str, Any]) -> str | None:
    """Return the correlation ID stashed on an ASGI scope by the middleware.

    Use this, not :func:`get_correlation_id`, anywhere that may run outside the
    middleware's context -- most importantly the catch-all 500 handler.
    """
    state = scope.get("state")
    if isinstance(state, dict):
        value = state.get("correlation_id")
        return value if isinstance(value, str) else None
    return None


def correlation_id_from_carrier(carrier: MutableMapping[str, str]) -> str | None:
    """Pull a usable correlation ID out of a carrier, deriving one from ``traceparent``.

    A caller that speaks only W3C still gets a stable ID: the trace ID is one.
    """
    normalised = {key.lower(): value for key, value in carrier.items()}
    explicit = sanitise_correlation_id(normalised.get(CORRELATION_ID_HEADER))
    if explicit:
        return explicit
    traceparent = normalised.get(TRACEPARENT_HEADER, "")
    parts = traceparent.split("-")
    if len(parts) >= 3 and len(parts[1]) == 32 and parts[1].strip("0"):
        return parts[1]
    return None


# ----------------------------------------------------------------------- logging


def _add_correlation_id(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Structlog processor: stamp every record with the ambient correlation ID."""
    correlation_id = get_correlation_id()
    if correlation_id:
        event_dict["correlation_id"] = correlation_id
    trace_id, span_id = current_trace_ids()
    if trace_id:
        event_dict["trace_id"] = trace_id
        event_dict["span_id"] = span_id
    return event_dict


def _rename_event(
    _logger: Any, _method: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    """Call the message field ``message``, as the shared log schema requires."""
    if "event" in event_dict:
        event_dict["message"] = event_dict.pop("event")
    return event_dict


def configure_logging(
    *,
    service: str,
    env: str,
    level: str = "INFO",
    json_output: bool = True,
) -> None:
    """Configure structlog and stdlib logging with the shared field set.

    Fixed base fields, per doc 01 section 5: ``timestamp``, ``level``, ``message``,
    ``service``, ``env``, ``correlation_id``, ``trace_id``, ``span_id``, and ``code``
    on errors (callers pass ``code=`` when logging a :class:`PlatformError`).

    ``json_output=False`` gives a human-readable console renderer -- for local dev
    only; anything deployed emits JSON so the log pipeline can index it.
    """
    numeric_level = logging.getLevelNamesMapping().get(level.upper(), logging.INFO)

    shared: list[Any] = [
        structlog.contextvars.merge_contextvars,
        structlog.stdlib.add_log_level,
        structlog.processors.TimeStamper(fmt="iso", utc=True),
        _add_correlation_id,
        structlog.processors.StackInfoRenderer(),
        structlog.processors.format_exc_info,
    ]
    renderer: Any = (
        structlog.processors.JSONRenderer()
        if json_output
        else structlog.dev.ConsoleRenderer(colors=False)
    )

    structlog.configure(
        processors=[*shared, _rename_event, renderer] if json_output else [*shared, renderer],
        wrapper_class=structlog.make_filtering_bound_logger(numeric_level),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )
    structlog.contextvars.bind_contextvars(service=service, env=env)
    logging.basicConfig(format="%(message)s", level=numeric_level, force=True)


def get_logger(name: str | None = None) -> Any:
    """Return a bound structlog logger."""
    return structlog.get_logger(name) if name else structlog.get_logger()


# ---------------------------------------------------------------- ASGI middleware

Scope = MutableMapping[str, Any]
Message = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[Message]]
Send = Callable[[Message], Awaitable[None]]
ASGIApp = Callable[[Scope, Receive, Send], Awaitable[None]]


class CorrelationIdMiddleware:
    """Pure-ASGI middleware that establishes the correlation ID for a request.

    Deliberately framework-free so the same class works in front of FastAPI here,
    Strawberry in the GraphQL repo, and the Dagster webserver.

    Inbound precedence: ``X-Correlation-Id`` if sane, else the ``traceparent`` trace
    ID, else a fresh UUID. The resolved value is echoed on the response and attached
    to the server span so logs and traces join up.
    """

    def __init__(self, app: ASGIApp, *, header: str = CORRELATION_ID_HEADER) -> None:
        """Wrap ``app``, reading and writing ``header``."""
        self.app = app
        self.header = header.lower()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Bind the ID, call downstream, and stamp the response header."""
        if scope["type"] not in ("http", "websocket"):
            await self.app(scope, receive, send)
            return

        headers = {
            key.decode("latin-1").lower(): value.decode("latin-1")
            for key, value in scope.get("headers", [])
        }
        correlation_id = correlation_id_from_carrier(headers) or new_correlation_id()
        token = set_correlation_id(correlation_id)
        # Also on the scope, not only in the contextvar. Starlette's
        # ServerErrorMiddleware -- the thing that turns an unhandled exception into
        # a 500 -- sits *outside* every user middleware, so by the time the
        # catch-all handler runs this middleware's `finally` has already reset the
        # contextvar. The scope survives, so the 500 still carries an ID. Without
        # this, the one response a caller most needs to quote is the one with
        # nothing to quote.
        scope.setdefault("state", {})["correlation_id"] = correlation_id
        annotate_span()

        async def send_with_header(message: Message) -> None:
            if message["type"] == "http.response.start":
                raw = list(message.get("headers", []))
                encoded = self.header.encode("latin-1")
                raw = [(k, v) for k, v in raw if k.lower() != encoded]
                raw.append((encoded, correlation_id.encode("latin-1")))
                message["headers"] = raw
            await send(message)

        try:
            await self.app(scope, receive, send_with_header)
        finally:
            _correlation_id.reset(token)


# ------------------------------------------------------------------- OTel set-up


def configure_tracing(
    *,
    service: str,
    env: str,
    version: str = "0.0.0",
    otlp_endpoint: str | None = None,
    console_export: bool = False,
) -> None:
    """Install the OpenTelemetry SDK with OTLP/HTTP export.

    ``otlp_endpoint`` points at the local Collector in dev (``compose.yaml`` runs
    one) and at the Collector sidecar or Application Insights exporter in Azure.
    With no endpoint and no console export, spans are still created and the
    correlation plumbing still works -- they are simply dropped, which is what we
    want in unit tests.
    """
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

    resource = Resource.create(
        {
            "service.name": service,
            "service.version": version,
            "deployment.environment": env,
        }
    )
    provider = TracerProvider(resource=resource)

    if otlp_endpoint:
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        provider.add_span_processor(
            BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{otlp_endpoint}/v1/traces"))
        )
    if console_export:
        provider.add_span_processor(BatchSpanProcessor(ConsoleSpanExporter()))

    trace.set_tracer_provider(provider)


def get_tracer(name: str) -> trace.Tracer:
    """Return a tracer for ``name``."""
    return trace.get_tracer(name)

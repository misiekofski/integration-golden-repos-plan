"""``new_relic_tracer`` rebuilt on OpenTelemetry, with the SAME public API (Lab 6 solution).

The ~70 functions keep ``@new_relic_tracer(name)`` and ``tracer_log(...)`` unchanged. What
changes underneath:

* The span continues the caller's trace: W3C ``traceparent`` from the HTTP headers or from the
  queue message properties (``carrier=``) instead of a new root per call.
* ``tracer_log`` writes a real log record with ``trace_id`` / ``span_id`` (logs in context)
  instead of stuffing lines into span attributes.
* New, optional helpers: ``outbound`` (a child span per call to SAP, Parsable, Blob, ...) and
  ``inject`` (put the trace context into an outgoing message).

Exporting: New Relic accepts OTLP. Point ``OTEL_EXPORTER_OTLP_ENDPOINT`` at it (or at a local
Jaeger) and set the api-key header; see lab6-tracing.md.
"""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable, Iterator, Mapping, MutableMapping
from contextlib import contextmanager
from typing import Any, TypeVar

from opentelemetry import propagate, trace
from opentelemetry.trace import SpanKind, Status, StatusCode

F = TypeVar("F", bound=Callable[..., Any])
_tracer = trace.get_tracer("tm.new_relic_tracer", "2.0")
log = logging.getLogger("tm")
BUSINESS_KEYS = ("parsable.", "sap.", "plant", "tm.")


class TraceContextFilter(logging.Filter):
    """Stamp every log record with the active trace and span id (New Relic: logs in context)."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Add ``trace_id`` and ``span_id``; never drop the record."""
        ctx = trace.get_current_span().get_span_context()
        record.trace_id = f"{ctx.trace_id:032x}" if ctx.is_valid else ""
        record.span_id = f"{ctx.span_id:016x}" if ctx.is_valid else ""
        return True


log.addFilter(TraceContextFilter())


def new_relic_tracer(
    name: str,
    *,
    kind: SpanKind = SpanKind.SERVER,
    carrier: Callable[..., Mapping[str, str] | None] | None = None,
) -> Callable[[F], F]:
    """Same decorator as before.

    Optional ``carrier(*args, **kwargs)`` returns the headers or message properties that hold
    ``traceparent``, so the span joins the caller's trace.
    """

    def decorate(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            headers = carrier(*args, **kwargs) if carrier else None
            parent = propagate.extract(dict(headers or {}))
            with _tracer.start_as_current_span(name, context=parent, kind=kind) as span:
                span.set_attribute("faas.trigger", "http" if kind == SpanKind.SERVER else "pubsub")
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    span.record_exception(exc)
                    span.set_status(Status(StatusCode.ERROR, str(exc)))
                    log.exception("%s failed", name)
                    raise

        return wrapper  # type: ignore[return-value]

    return decorate


def tracer_log(message: str, **fields: object) -> None:
    """Same call as before; now a log record (with trace_id) plus searchable span attributes."""
    span = trace.get_current_span()
    for key, value in fields.items():
        if key.startswith(BUSINESS_KEYS):
            span.set_attribute(key, str(value))
    log.info(message, extra={"fields": fields})


@contextmanager
def outbound(system: str, operation: str, **attributes: object) -> Iterator[trace.Span]:
    """Open a CLIENT child span for one outbound call (SAP, Parsable, Blob, ...)."""
    with _tracer.start_as_current_span(f"{system} {operation}", kind=SpanKind.CLIENT) as span:
        span.set_attribute("peer.service", system)
        for key, value in attributes.items():
            span.set_attribute(key, str(value))
        yield span


def inject(carrier: MutableMapping[str, str]) -> MutableMapping[str, str]:
    """Write the current trace context into outgoing headers or message properties."""
    propagate.inject(carrier)
    return carrier

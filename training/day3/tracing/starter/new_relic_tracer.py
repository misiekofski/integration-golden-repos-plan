"""``new_relic_tracer`` on OpenTelemetry, same public API (Lab 6: you write it).

Keep ``@new_relic_tracer(name)`` and ``tracer_log(message, **fields)`` working exactly as
before: 70 functions call them. Add two optional helpers: ``outbound`` and ``inject``.

Run ``python demo.py --tracer starter`` after each TODO and watch the waterfall change.
"""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable, Iterator, Mapping, MutableMapping
from contextlib import contextmanager
from typing import Any, TypeVar

from opentelemetry import propagate, trace  # noqa: F401 - you will need propagate
from opentelemetry.trace import SpanKind

F = TypeVar("F", bound=Callable[..., Any])
_tracer = trace.get_tracer("tm.new_relic_tracer", "2.0")
log = logging.getLogger("tm")


def new_relic_tracer(
    name: str,
    *,
    kind: SpanKind = SpanKind.SERVER,
    carrier: Callable[..., Mapping[str, str] | None] | None = None,
) -> Callable[[F], F]:
    """TODO 1: continue the caller's trace.

    ``carrier(*args, **kwargs)`` (optional) returns the dict that holds ``traceparent``:
    HTTP headers, or the properties of a queue message. Extract the context from it
    (``propagate.extract``) and start the span as its child. Record exceptions on the span.
    """

    def decorate(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            with _tracer.start_as_current_span(name, kind=kind):
                return fn(*args, **kwargs)

        return wrapper  # type: ignore[return-value]

    return decorate


def tracer_log(message: str, **fields: object) -> None:
    """TODO 2: logs in context.

    Write a normal log record that carries trace_id and span_id (a ``logging.Filter`` on the
    "tm" logger is one way), and put business keys (parsable.*, sap.*, plant) on the span as
    attributes so New Relic can search by them. Don't put log lines into span attributes.
    """
    log.info(message)


@contextmanager
def outbound(system: str, operation: str, **attributes: object) -> Iterator[None]:
    """TODO 3: one CLIENT child span per call to SAP, Parsable, Blob... (peer.service=system)."""
    yield None


def inject(carrier: MutableMapping[str, str]) -> MutableMapping[str, str]:
    """TODO 4: write the current context into an outgoing message (``propagate.inject``)."""
    return carrier

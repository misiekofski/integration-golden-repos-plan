"""Stand-in for the current TM ``new_relic_tracer`` (as seen in the kick-off screenshots).

One span per function call, and every log line stuffed into that span as an attribute. The
real module talks to New Relic; this stand-in uses the OpenTelemetry SDK so the demo can show
the result. The public API is what matters: ``@new_relic_tracer(name)`` and ``tracer_log``.
Replace it with their real signature once we have it (pre-work).
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any, TypeVar

from opentelemetry import context, trace

F = TypeVar("F", bound=Callable[..., Any])
_tracer = trace.get_tracer("tm.new_relic_tracer")
_lines: ContextVar[list[str] | None] = ContextVar("tm_log_lines", default=None)


def new_relic_tracer(name: str) -> Callable[[F], F]:
    """Wrap a function in one span. Every call starts a NEW trace (no context is read)."""

    def decorate(fn: F) -> F:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # A fresh root: nothing links this call to the caller or to the message it handles.
            with _tracer.start_as_current_span(name, context=context.Context()) as span:
                lines: list[str] = []
                token = _lines.set(lines)
                try:
                    return fn(*args, **kwargs)
                except Exception as exc:
                    span.set_attribute("error.message", str(exc))
                    raise
                finally:
                    for i, line in enumerate(lines):
                        span.set_attribute(f"log.{i}", line)  # logs as span attributes
                    _lines.reset(token)

        return wrapper  # type: ignore[return-value]

    return decorate


def tracer_log(message: str, **fields: object) -> None:
    """Append a log line to the current span (visible only when the span ends)."""
    lines = _lines.get()
    if lines is not None:
        lines.append(f"{message} {fields}" if fields else message)

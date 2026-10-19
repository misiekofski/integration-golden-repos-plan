"""Deprecation as a build gate, not a policy document.

Doc 02 calls this "the clearest example in the whole programme of governance
implemented as a build gate instead of a policy document", and it is three small
pieces:

1. ``contracts/deprecations.yaml`` -- the register. Operation, deprecated-on,
   sunset-on, replacement, reason.
2. :func:`deprecated_operation` -- a decorator that emits RFC 8594 ``Deprecation``
   and ``Sunset`` headers plus a ``Link`` to the replacement, reading the dates
   from that file. Marking an operation deprecated and telling callers are then the
   same act, so they cannot drift.
3. :func:`check_deprecations` -- run by ``scripts/check_deprecations.py`` in CI
   (gate 6a). Fails the build if an operation is ``deprecated: true`` in the spec
   but missing from the register, or registered with a sunset date in the past.

The failure mode this prevents is the ordinary one: an operation is marked
deprecated in the spec, nobody is told when it disappears, and three years later
nobody dares remove it.
"""

from __future__ import annotations

import functools
from collections.abc import Awaitable, Callable
from datetime import UTC, date, datetime, time
from email.utils import format_datetime
from pathlib import Path
from typing import Any, ParamSpec, TypeVar

import yaml
from fastapi import Response
from pydantic import BaseModel, ConfigDict, Field

P = ParamSpec("P")
R = TypeVar("R")

#: ``src/orders_api/deprecation.py`` -> ``src/orders_api`` -> ``src`` -> repo root.
DEPRECATIONS_PATH = Path(__file__).resolve().parents[2] / "contracts" / "deprecations.yaml"


class DeprecationEntry(BaseModel):
    """One row of the deprecation register."""

    model_config = ConfigDict(extra="forbid")

    operation_id: str = Field(description="operationId as it appears in the OpenAPI document.")
    deprecated_on: date = Field(description="Date the deprecation was announced.")
    sunset_on: date = Field(description="Date the operation stops working.")
    replacement: str = Field(description="operationId or URL that replaces it.")
    reason: str = Field(description="Why, in one sentence, for the changelog.")

    @property
    def sunset_header(self) -> str:
        """Return the ``Sunset`` value as the HTTP-date RFC 8594 requires.

        Midnight UTC on the sunset date. The timezone is explicit because
        ``format_datetime(usegmt=True)`` refuses a naive datetime -- correctly, since
        "midnight" without a zone is up to 26 hours of ambiguity in a header whose
        whole purpose is to name a deadline.
        """
        midnight_utc = datetime.combine(self.sunset_on, time(0, 0), tzinfo=UTC)
        return format_datetime(midnight_utc, usegmt=True)


class DeprecationRegister(BaseModel):
    """The whole register, keyed by ``operationId``."""

    model_config = ConfigDict(extra="forbid")

    deprecations: list[DeprecationEntry] = Field(default_factory=list)

    def by_operation(self) -> dict[str, DeprecationEntry]:
        """Return the entries keyed by operation ID."""
        return {entry.operation_id: entry for entry in self.deprecations}


@functools.lru_cache(maxsize=1)
def load_register(path: Path | None = None) -> DeprecationRegister:
    """Load and cache the register.

    A missing file is an empty register, not a crash: a fresh template repo made
    from this one has no deprecations yet, and should still boot.
    """
    target = path or DEPRECATIONS_PATH
    if not target.exists():
        return DeprecationRegister()
    raw = yaml.safe_load(target.read_text(encoding="utf-8")) or {}
    return DeprecationRegister.model_validate(raw)


def deprecated_operation(
    operation_id: str,
) -> Callable[[Callable[P, Awaitable[R]]], Callable[P, Awaitable[R]]]:
    """Emit RFC 8594 deprecation headers for ``operation_id``.

    The decorated handler must take a ``response: Response`` parameter -- FastAPI
    injects it, and ``functools.wraps`` keeps the signature visible to FastAPI's
    introspection so the decorator is invisible in the generated spec.

    An operation decorated here but absent from the register emits nothing and the
    CI gate fails the build, which is the intended loud failure.
    """

    def decorate(handler: Callable[P, Awaitable[R]]) -> Callable[P, Awaitable[R]]:
        @functools.wraps(handler)
        async def wrapper(*args: P.args, **kwargs: P.kwargs) -> R:
            result = await handler(*args, **kwargs)
            response = kwargs.get("response")
            entry = load_register().by_operation().get(operation_id)
            if isinstance(response, Response) and entry is not None:
                # "true" rather than a date: RFC 8594 allows both, and callers
                # overwhelmingly parse for presence.
                response.headers["Deprecation"] = "true"
                response.headers["Sunset"] = entry.sunset_header
                response.headers["Link"] = f'<{entry.replacement}>; rel="successor-version"'
            return result

        return wrapper

    return decorate


def check_deprecations(
    spec: dict[str, Any], register: DeprecationRegister, *, today: date | None = None
) -> list[str]:
    """Return the problems CI should fail on. An empty list means the gate passes.

    Three rules:

    * Every operation marked ``deprecated: true`` has a register entry.
    * Every register entry points at an operation that still exists -- otherwise the
      register accumulates ghosts.
    * No entry is past its sunset date while the operation is still served.
    """
    problems: list[str] = []
    entries = register.by_operation()
    now = today or date.today()

    deprecated_ops: set[str] = set()
    all_ops: set[str] = set()
    for path, operations in (spec.get("paths") or {}).items():
        for method, operation in operations.items():
            if method.lower() not in {"get", "put", "post", "delete", "patch", "head", "options"}:
                continue
            operation_id = operation.get("operationId")
            if not operation_id:
                problems.append(f"{method.upper()} {path} has no operationId")
                continue
            all_ops.add(operation_id)
            if operation.get("deprecated") is True:
                deprecated_ops.add(operation_id)

    for operation_id in sorted(deprecated_ops - entries.keys()):
        problems.append(
            f"Operation '{operation_id}' is deprecated in the spec but has no entry in "
            "contracts/deprecations.yaml. Add one with a sunset date and a replacement."
        )
    for operation_id in sorted(entries.keys() - deprecated_ops):
        if operation_id in all_ops:
            problems.append(
                f"Operation '{operation_id}' is in contracts/deprecations.yaml but is not "
                "marked 'deprecated: true' in the spec."
            )
        else:
            problems.append(
                f"contracts/deprecations.yaml lists '{operation_id}', which no longer exists "
                "in the spec. Remove the entry once the sunset has passed and the code is gone."
            )
    for operation_id in sorted(deprecated_ops & entries.keys()):
        entry = entries[operation_id]
        if entry.sunset_on < now:
            problems.append(
                f"Operation '{operation_id}' passed its sunset date ({entry.sunset_on}) "
                f"but is still served. Remove it, or move the date with a changelog entry."
            )
        if entry.deprecated_on > entry.sunset_on:
            problems.append(f"Operation '{operation_id}' has deprecated_on after sunset_on.")

    return problems

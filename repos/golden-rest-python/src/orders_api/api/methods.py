"""Correct ``Allow`` headers, and an ``OPTIONS`` that answers.

Found by the contract suite (gate 8), which is the advertisement for running it:
nobody writes a test for ``OPTIONS /v1/customers`` by hand, and a generator reading
the contract tries every method on every path as a matter of course.

The bug it found is in every FastAPI application and is easy to miss. FastAPI
registers **one route object per operation**, so ``GET /v1/customers`` and
``POST /v1/customers`` are two routes that happen to share a path. Starlette's 405
comes from the first route whose path matched, and the ``Allow`` header therefore
lists only *that route's* methods -- ``Allow: GET`` on a path that also accepts
POST.

RFC 9110 section 10.2.1 is unambiguous: a 405 **must** generate an ``Allow`` header
listing the methods the target resource supports. A client that honours it -- or a
gateway, or a generated SDK doing method discovery -- is actively misled by a
partial list. The fix is to take the union across every route sharing the path.

``OPTIONS`` gets the same treatment: FastAPI registers none, so it 405s, which is
both wrong and useless for discovery.

**Why an explicit index rather than walking ``app.routes``.** Starlette wraps
included routers in a private container whose shape is an implementation detail and
has already changed once. Walking it would work today and break on an upgrade, in a
way no test would obviously attribute to the upgrade. The app factory already names
every ``(router, prefix)`` pair it mounts, so the index is built from that list --
no private API, and the failure mode if someone adds a router and forgets the index
is a visible missing ``Allow``, not a crash.
"""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable, Iterable
from dataclasses import dataclass

from fastapi import APIRouter, FastAPI, Request, Response
from fastapi.routing import APIRoute

ALWAYS_ALLOWED = frozenset({"OPTIONS"})
"""Always advertised: this module answers OPTIONS for any path that routes."""

_PARAM = re.compile(r"\{[^}/]+\}")


def _to_regex(path_template: str) -> re.Pattern[str]:
    """Compile ``/v1/orders/{order_id}/lines`` into a matcher for concrete paths."""
    escaped = re.escape(path_template)
    # re.escape leaves `{`/`}` alone on 3.12 but escapes nothing inside them that
    # matters; substitute the whole placeholder for a single-segment wildcard.
    pattern = _PARAM.sub(r"[^/]+", escaped.replace(r"\{", "{").replace(r"\}", "}"))
    return re.compile(f"^{pattern}$")


@dataclass(frozen=True, slots=True)
class MethodIndex:
    """Which methods each routable path template supports."""

    entries: tuple[tuple[re.Pattern[str], frozenset[str]], ...]

    @classmethod
    def build(cls, mounted: Iterable[tuple[APIRouter, str]]) -> MethodIndex:
        """Build the index from the ``(router, prefix)`` pairs the app mounts."""
        by_template: dict[str, set[str]] = {}
        for router, prefix in mounted:
            for route in router.routes:
                if not isinstance(route, APIRoute):
                    continue
                by_template.setdefault(prefix + route.path, set()).update(route.methods or set())

        entries: list[tuple[re.Pattern[str], frozenset[str]]] = []
        for template, methods in by_template.items():
            resolved = set(methods)
            if "GET" in resolved:
                # Starlette answers HEAD wherever GET is registered.
                resolved.add("HEAD")
            entries.append((_to_regex(template), frozenset(resolved | ALWAYS_ALLOWED)))
        return cls(entries=tuple(entries))

    def methods_for(self, path: str) -> frozenset[str]:
        """Return every method supported at ``path``, or an empty set if unrouted."""
        matched: set[str] = set()
        for pattern, methods in self.entries:
            if pattern.match(path):
                matched |= methods
        return frozenset(matched)


def install_method_handling(app: FastAPI, mounted: Iterable[tuple[APIRouter, str]]) -> None:
    """Attach the index to the app and register the middleware.

    Called by the app factory with the same list it mounts, so the two cannot
    disagree about which routers exist.
    """
    app.state.method_index = MethodIndex.build(mounted)
    app.middleware("http")(method_handling_middleware)


async def method_handling_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Answer ``OPTIONS`` and repair the ``Allow`` header on a 405."""
    index: MethodIndex | None = getattr(request.app.state, "method_index", None)

    if index is not None and request.method == "OPTIONS":
        allowed = index.methods_for(request.url.path)
        if allowed:
            # 204, not 200: there is no body, and a zero-length 200 makes some
            # caches and clients wait for content that never arrives.
            return Response(status_code=204, headers={"Allow": ", ".join(sorted(allowed))})
        # No route at all: fall through so the 404 handler owns the response. A
        # 204 here would confirm to a scanner that the path exists.

    response = await call_next(request)

    if index is not None and response.status_code == 405:
        allowed = index.methods_for(request.url.path)
        if allowed:
            response.headers["Allow"] = ", ".join(sorted(allowed))

    return response

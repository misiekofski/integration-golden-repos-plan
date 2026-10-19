"""Problem Details mapping for the whole application.

Doc 02: "A single exception handler maps domain exceptions to Problem Details.
Nothing returns a bare FastAPI default error."

There are four ways an error can reach the edge, and all four land in the same
envelope:

1. :class:`PlatformError` -- raised deliberately. Carries its own code and status.
2. :class:`~fastapi.exceptions.RequestValidationError` -- Pydantic rejected the
   request. Reshaped into ``VALIDATION_FAILED`` with field-level ``violations``.
3. :class:`~starlette.exceptions.HTTPException` -- raised by FastAPI itself, chiefly
   404 for an unrouted path and 405. Mapped onto the nearest code.
4. Anything else -- a bug. Logged with the traceback, returned as ``INTERNAL_ERROR``
   with no detail at all.

``tests/unit/test_error_envelope.py`` asserts that every 4xx and 5xx the app can
produce has ``content-type: application/problem+json`` and a ``code``.
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from integration_platform.errors import (
    PROBLEM_CONTENT_TYPE,
    ErrorCode,
    FieldViolation,
    PlatformError,
    status_for,
    title_for,
    type_uri_for,
)
from integration_platform.observability import (
    CORRELATION_ID_HEADER,
    correlation_id_from_scope,
    get_correlation_id,
    get_logger,
)

log = get_logger(__name__)

_STATUS_TO_CODE: dict[int, ErrorCode] = {
    400: ErrorCode.VALIDATION_FAILED,
    401: ErrorCode.UNAUTHENTICATED,
    403: ErrorCode.FORBIDDEN,
    404: ErrorCode.NOT_FOUND,
    405: ErrorCode.VALIDATION_FAILED,
    409: ErrorCode.CONFLICT,
    412: ErrorCode.PRECONDITION_FAILED,
    413: ErrorCode.PAYLOAD_TOO_LARGE,
    415: ErrorCode.UNSUPPORTED_MEDIA_TYPE,
    422: ErrorCode.VALIDATION_FAILED,
    429: ErrorCode.RATE_LIMITED,
    503: ErrorCode.UPSTREAM_UNAVAILABLE,
    504: ErrorCode.UPSTREAM_TIMEOUT,
}


def _problem_response(
    request: Request,
    *,
    status: int,
    code: ErrorCode,
    title: str,
    detail: str | None,
    violations: list[FieldViolation] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Build the one response shape this service returns for every failure."""
    # The contextvar first, the scope second. The scope fallback is what keeps a
    # correlation ID on the 500 produced by Starlette's ServerErrorMiddleware,
    # which runs outside CorrelationIdMiddleware and therefore after it has reset
    # the contextvar. That response is precisely the one a caller needs to quote.
    correlation_id = get_correlation_id() or correlation_id_from_scope(request.scope)
    body: dict[str, Any] = {
        "type": type_uri_for(code),
        "title": title,
        "status": status,
        "code": code.value,
        "instance": request.url.path,
    }
    if detail:
        body["detail"] = detail
    if correlation_id:
        body["correlationId"] = correlation_id
    if violations:
        body["violations"] = [v.model_dump(exclude_none=True) for v in violations]

    response_headers = dict(headers or {})
    if correlation_id:
        response_headers[CORRELATION_ID_HEADER] = correlation_id
    return JSONResponse(
        status_code=status,
        content=body,
        media_type=PROBLEM_CONTENT_TYPE,
        headers=response_headers,
    )


def _violations_from_pydantic(errors: list[dict[str, Any]]) -> list[FieldViolation]:
    """Flatten Pydantic's error list into our field-level violations.

    Pydantic's ``loc`` is a tuple like ``("body", "lines", 0, "quantity")``. We drop
    the leading location marker and join the rest, which gives the caller a path they
    can actually find in the document they sent.
    """
    violations: list[FieldViolation] = []
    for error in errors:
        location = [str(part) for part in error.get("loc", ())]
        if location and location[0] in ("body", "query", "path", "header", "cookie"):
            location = location[1:]
        violations.append(
            FieldViolation(
                field=".".join(location) or "(request)",
                message=str(error.get("msg", "is invalid")),
                code=str(error.get("type")) if error.get("type") else None,
            )
        )
    return violations


async def handle_platform_error(request: Request, exc: Exception) -> JSONResponse:
    """Render a deliberately-raised :class:`PlatformError`."""
    assert isinstance(exc, PlatformError)  # noqa: S101 -- handler is registered by type
    if exc.status >= 500:
        log.error(
            "request_failed",
            code=exc.code.value,
            status=exc.status,
            path=request.url.path,
            exc_info=exc,
        )
    else:
        log.info(
            "request_rejected",
            code=exc.code.value,
            status=exc.status,
            path=request.url.path,
            detail=exc.detail,
        )
    return _problem_response(
        request,
        status=exc.status,
        code=exc.code,
        title=exc.title,
        # 5xx detail is suppressed: it is for us, and it is in the log line above.
        detail=exc.detail if exc.status < 500 else None,
        violations=exc.violations,
        headers=exc.headers,
    )


async def handle_validation_error(request: Request, exc: Exception) -> JSONResponse:
    """Reshape FastAPI's 422 into the shared envelope with field-level detail."""
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    violations = _violations_from_pydantic(list(exc.errors()))
    log.info(
        "request_rejected",
        code=ErrorCode.VALIDATION_FAILED.value,
        status=422,
        path=request.url.path,
        violation_count=len(violations),
    )
    return _problem_response(
        request,
        status=422,
        code=ErrorCode.VALIDATION_FAILED,
        title=title_for(ErrorCode.VALIDATION_FAILED),
        detail="The request body or parameters did not pass validation.",
        violations=violations,
    )


async def handle_http_exception(request: Request, exc: Exception) -> JSONResponse:
    """Map Starlette's own exceptions -- 404 on an unrouted path, 405, and friends."""
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    code = _STATUS_TO_CODE.get(exc.status_code, ErrorCode.INTERNAL_ERROR)
    detail = exc.detail if isinstance(exc.detail, str) else None
    headers = dict(exc.headers or {})
    return _problem_response(
        request,
        status=exc.status_code,
        code=code,
        title=title_for(code) if exc.status_code == status_for(code) else str(detail or "Error"),
        detail=detail,
        headers=headers,
    )


async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Last resort. Log everything, tell the caller nothing but the correlation ID."""
    log.error(
        "request_failed_unexpectedly",
        code=ErrorCode.INTERNAL_ERROR.value,
        status=500,
        path=request.url.path,
        exc_info=exc,
    )
    return _problem_response(
        request,
        status=500,
        code=ErrorCode.INTERNAL_ERROR,
        title=title_for(ErrorCode.INTERNAL_ERROR),
        detail=None,
    )


def install_error_handlers(app: FastAPI) -> None:
    """Register every handler. Called once by the app factory."""
    app.add_exception_handler(PlatformError, handle_platform_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_exception)
    app.add_exception_handler(Exception, handle_unexpected_error)


PROBLEM_RESPONSES: dict[int | str, dict[str, Any]] = {
    code: {
        "description": title_for(error),
        "content": {PROBLEM_CONTENT_TYPE: {"schema": {"$ref": "#/components/schemas/Problem"}}},
    }
    for code, error in (
        (400, ErrorCode.VALIDATION_FAILED),
        (401, ErrorCode.UNAUTHENTICATED),
        (403, ErrorCode.FORBIDDEN),
        (404, ErrorCode.NOT_FOUND),
        (409, ErrorCode.CONFLICT),
        (412, ErrorCode.PRECONDITION_FAILED),
        (422, ErrorCode.VALIDATION_FAILED),
        (429, ErrorCode.RATE_LIMITED),
        (500, ErrorCode.INTERNAL_ERROR),
    )
}
"""Reusable OpenAPI response block.

Spectral's ``dbb-error-responses`` rule requires every operation to document 400,
401, 403 and 500 at minimum. Rather than let each router hand-roll that (and drift),
operations spread this dict and the spec stays consistent.
"""

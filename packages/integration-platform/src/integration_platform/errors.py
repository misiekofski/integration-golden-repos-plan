"""The one error taxonomy, expressed natively per protocol.

Doc 01 section 4. Keep the enum small -- a 60-code taxonomy is never used. Every
service maps its domain failures onto these codes; REST renders them as RFC 9457
Problem Details, GraphQL as ``extensions.code``, ETL as a run-record classification.
"""

from __future__ import annotations

from enum import StrEnum
from typing import Any, Self

from pydantic import BaseModel, ConfigDict, Field

PROBLEM_CONTENT_TYPE = "application/problem+json"
"""RFC 9457 media type. Every non-2xx REST response uses it."""

PROBLEM_TYPE_BASE = "https://errors.dbb.example/integration"
"""Base URI for ``type``. Dereferenceable docs live behind it, one page per code."""


class ErrorCode(StrEnum):
    """Stable, machine-readable failure codes.

    Stable means: a consumer may branch on these strings, so renaming one is a
    breaking change and goes through the deprecation process like any other
    contract change.
    """

    # --- the caller's fault ---------------------------------------------
    VALIDATION_FAILED = "VALIDATION_FAILED"
    NOT_FOUND = "NOT_FOUND"
    CONFLICT = "CONFLICT"
    PRECONDITION_FAILED = "PRECONDITION_FAILED"
    PAYLOAD_TOO_LARGE = "PAYLOAD_TOO_LARGE"
    UNSUPPORTED_MEDIA_TYPE = "UNSUPPORTED_MEDIA_TYPE"
    RATE_LIMITED = "RATE_LIMITED"

    # --- the caller's identity ------------------------------------------
    UNAUTHENTICATED = "UNAUTHENTICATED"
    FORBIDDEN = "FORBIDDEN"

    # --- our fault, or our dependency's ---------------------------------
    UPSTREAM_TIMEOUT = "UPSTREAM_TIMEOUT"
    UPSTREAM_UNAVAILABLE = "UPSTREAM_UNAVAILABLE"
    INTERNAL_ERROR = "INTERNAL_ERROR"

    # --- contract and data quality (the ETL repo leans on these) --------
    CONTRACT_VIOLATION = "CONTRACT_VIOLATION"
    SCHEMA_DRIFT = "SCHEMA_DRIFT"
    QUALITY_THRESHOLD_BREACHED = "QUALITY_THRESHOLD_BREACHED"


_DEFAULTS: dict[ErrorCode, tuple[int, str]] = {
    ErrorCode.VALIDATION_FAILED: (422, "Request validation failed"),
    ErrorCode.NOT_FOUND: (404, "Resource not found"),
    ErrorCode.CONFLICT: (409, "Conflicting state"),
    ErrorCode.PRECONDITION_FAILED: (412, "Precondition failed"),
    ErrorCode.PAYLOAD_TOO_LARGE: (413, "Payload too large"),
    ErrorCode.UNSUPPORTED_MEDIA_TYPE: (415, "Unsupported media type"),
    ErrorCode.RATE_LIMITED: (429, "Rate limit exceeded"),
    ErrorCode.UNAUTHENTICATED: (401, "Authentication required"),
    ErrorCode.FORBIDDEN: (403, "Insufficient scope"),
    ErrorCode.UPSTREAM_TIMEOUT: (504, "Upstream timed out"),
    ErrorCode.UPSTREAM_UNAVAILABLE: (503, "Upstream unavailable"),
    ErrorCode.INTERNAL_ERROR: (500, "Internal server error"),
    ErrorCode.CONTRACT_VIOLATION: (422, "Contract violation"),
    ErrorCode.SCHEMA_DRIFT: (422, "Schema drift detected"),
    ErrorCode.QUALITY_THRESHOLD_BREACHED: (422, "Data quality threshold breached"),
}


def status_for(code: ErrorCode) -> int:
    """Return the default HTTP status for ``code``."""
    return _DEFAULTS[code][0]


def title_for(code: ErrorCode) -> str:
    """Return the default human-readable title for ``code``."""
    return _DEFAULTS[code][1]


def type_uri_for(code: ErrorCode) -> str:
    """Return the dereferenceable ``type`` URI for ``code``."""
    slug = code.value.lower().replace("_", "-")
    return f"{PROBLEM_TYPE_BASE}/{slug}"


class FieldViolation(BaseModel):
    """One field-level problem, used by ``VALIDATION_FAILED`` responses."""

    model_config = ConfigDict(frozen=True)

    field: str = Field(description="Dotted path to the offending field.")
    message: str = Field(description="What is wrong with it, in plain language.")
    code: str | None = Field(default=None, description="Validator that rejected it.")


class ProblemDetails(BaseModel):
    """RFC 9457 Problem Details, plus the two extensions every DBB service carries.

    ``code`` is what machines branch on; ``correlationId`` is what a human pastes
    into the trace search when they phone support.
    """

    model_config = ConfigDict(populate_by_name=True, extra="allow")

    type: str = Field(description="URI identifying the problem kind.")
    title: str = Field(description="Short, human-readable summary, stable per type.")
    status: int = Field(description="HTTP status code, duplicated for offline readers.")
    detail: str | None = Field(default=None, description="This occurrence, in prose.")
    instance: str | None = Field(default=None, description="URI of this occurrence.")
    code: ErrorCode = Field(description="Stable machine-readable code.")
    correlation_id: str | None = Field(
        default=None,
        serialization_alias="correlationId",
        validation_alias="correlationId",
        description="Correlation ID for this request; also returned as a header.",
    )
    violations: list[FieldViolation] | None = Field(
        default=None, description="Field-level detail for validation failures."
    )

    def to_response_dict(self) -> dict[str, Any]:
        """Serialise with wire names (``correlationId``), dropping empty members."""
        return self.model_dump(by_alias=True, exclude_none=True, mode="json")


class PlatformError(Exception):
    """Base for every failure a service raises deliberately.

    Anything reaching the edge as a bare :class:`Exception` is a bug: it becomes
    ``INTERNAL_ERROR`` and its detail is suppressed, because we do not leak internals.
    """

    code: ErrorCode = ErrorCode.INTERNAL_ERROR

    def __init__(
        self,
        detail: str | None = None,
        *,
        code: ErrorCode | None = None,
        status: int | None = None,
        title: str | None = None,
        violations: list[FieldViolation] | None = None,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Build an error. Everything but ``detail`` falls back to the code's defaults."""
        self.code = code or type(self).code
        self.status = status if status is not None else status_for(self.code)
        self.title = title or title_for(self.code)
        self.detail = detail
        self.violations = violations
        self.headers = headers or {}
        super().__init__(detail or self.title)

    def to_problem(
        self, *, instance: str | None = None, correlation_id: str | None = None
    ) -> ProblemDetails:
        """Render as Problem Details. ``detail`` is dropped for 5xx -- never leak internals."""
        safe_detail = self.detail if self.status < 500 else None
        return ProblemDetails(
            type=type_uri_for(self.code),
            title=self.title,
            status=self.status,
            detail=safe_detail,
            instance=instance,
            code=self.code,
            correlation_id=correlation_id,
            violations=self.violations,
        )

    @classmethod
    def of(cls, code: ErrorCode, detail: str | None = None, **kwargs: Any) -> Self:
        """Construct an error for an arbitrary code without a dedicated subclass."""
        return cls(detail, code=code, **kwargs)


class ValidationFailed(PlatformError):
    """The request was syntactically fine but semantically wrong."""

    code = ErrorCode.VALIDATION_FAILED


class NotFound(PlatformError):
    """The addressed resource does not exist (or the caller may not learn that it does)."""

    code = ErrorCode.NOT_FOUND


class Conflict(PlatformError):
    """The request collides with current state -- duplicate key, illegal transition."""

    code = ErrorCode.CONFLICT


class PreconditionFailed(PlatformError):
    """An ``If-Match`` / version precondition did not hold."""

    code = ErrorCode.PRECONDITION_FAILED


class Unauthenticated(PlatformError):
    """No usable credential was presented."""

    code = ErrorCode.UNAUTHENTICATED


class Forbidden(PlatformError):
    """A valid credential without the scope this operation requires."""

    code = ErrorCode.FORBIDDEN


class RateLimited(PlatformError):
    """The caller exceeded their quota. Always set ``Retry-After``."""

    code = ErrorCode.RATE_LIMITED

    def __init__(
        self, detail: str | None = None, *, retry_after_seconds: int = 60, **kwargs: Any
    ) -> None:
        """Build the error and emit the ``Retry-After`` header callers need."""
        headers = {"Retry-After": str(retry_after_seconds), **kwargs.pop("headers", {})}
        super().__init__(detail, headers=headers, **kwargs)


class UpstreamTimeout(PlatformError):
    """A dependency did not answer inside its budget."""

    code = ErrorCode.UPSTREAM_TIMEOUT


class UpstreamUnavailable(PlatformError):
    """A dependency refused, or failed in a way retrying will not immediately fix."""

    code = ErrorCode.UPSTREAM_UNAVAILABLE


class ContractViolation(PlatformError):
    """Data did not match its published contract."""

    code = ErrorCode.CONTRACT_VIOLATION


class SchemaDrift(PlatformError):
    """A source changed shape without going through the contract process."""

    code = ErrorCode.SCHEMA_DRIFT

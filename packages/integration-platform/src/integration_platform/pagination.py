"""The canonical pagination implementation.

Doc 02: "the component most likely to be copy-pasted into real projects, so it
deserves to be genuinely good, fully typed, and reusable".

Cursor-based by default. The cursor is **opaque and signed**: opaque so we can
change its contents without a breaking change, signed so a caller cannot hand us a
forged cursor and page through someone else's data or inject a sort column. Offset
pagination is offered as a documented second option, with its trade-off stated in
the OpenAPI description rather than hidden in a wiki.

Filtering is deliberately *not* here. A generic filter grammar is the single most
common way a REST API becomes un-cacheable, un-indexable and impossible to version;
each router allowlists the handful of filters it supports. The lab discusses why.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import hmac
import json
from dataclasses import dataclass
from typing import Any, Literal, Self

from pydantic import BaseModel, ConfigDict, Field

from integration_platform.errors import ValidationFailed

DEFAULT_LIMIT = 50
MAX_LIMIT = 200


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def _b64url_decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    return base64.urlsafe_b64decode(value + padding)


@dataclass(frozen=True, slots=True)
class CursorCodec:
    """Encodes and decodes opaque, tamper-evident cursors.

    The payload is a small JSON object -- the sort key of the last row and the sort
    direction -- with an HMAC appended. The secret comes from Key Vault in Azure and
    from ``.env`` locally; rotating it invalidates outstanding cursors, which is
    acceptable (a client re-requests page one) and is documented.
    """

    secret: bytes
    version: str = "v1"

    @classmethod
    def from_secret(cls, secret: str) -> Self:
        """Build a codec from a configured secret string."""
        if len(secret) < 16:
            raise ValueError("Cursor signing secret must be at least 16 characters")
        return cls(secret=secret.encode("utf-8"))

    def _sign(self, payload: bytes) -> str:
        return _b64url_encode(hmac.new(self.secret, payload, hashlib.sha256).digest()[:16])

    def encode(self, payload: dict[str, Any]) -> str:
        """Return an opaque cursor for ``payload``."""
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        return f"{self.version}.{_b64url_encode(raw)}.{self._sign(raw)}"

    def decode(self, cursor: str) -> dict[str, Any]:
        """Return the payload of ``cursor``, or raise :class:`ValidationFailed`.

        Every rejection returns the same message. Distinguishing "bad signature"
        from "malformed base64" tells an attacker how far they got.
        """
        rejected = ValidationFailed("The cursor is not valid; request the first page again.")
        parts = cursor.split(".")
        if len(parts) != 3 or parts[0] != self.version:
            raise rejected
        _, body, signature = parts
        try:
            raw = _b64url_decode(body)
        except (binascii.Error, ValueError) as exc:
            raise rejected from exc
        if not hmac.compare_digest(self._sign(raw), signature):
            raise rejected
        try:
            payload = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise rejected from exc
        if not isinstance(payload, dict):
            raise rejected
        return payload


class PageParams(BaseModel):
    """Validated pagination inputs, as they arrive on the query string."""

    model_config = ConfigDict(frozen=True)

    limit: int = Field(
        default=DEFAULT_LIMIT,
        ge=1,
        le=MAX_LIMIT,
        description=f"Page size, 1-{MAX_LIMIT}. Defaults to {DEFAULT_LIMIT}.",
    )
    cursor: str | None = Field(
        default=None,
        description="Opaque cursor from a previous response's `nextCursor`.",
    )
    offset: int | None = Field(
        default=None,
        ge=0,
        description=(
            "Offset pagination, an alternative to `cursor`. Simpler for a UI with "
            "numbered pages; unstable under concurrent writes and O(n) deep in the "
            "result set. Prefer `cursor`."
        ),
    )

    def model_post_init(self, _context: Any, /) -> None:
        """Reject the ambiguous combination rather than silently picking one."""
        if self.cursor is not None and self.offset is not None:
            raise ValidationFailed("Use either `cursor` or `offset`, not both.")


class PageInfo(BaseModel):
    """The pagination envelope members, split out so every list response matches."""

    model_config = ConfigDict(populate_by_name=True)

    limit: int = Field(description="Page size that was applied.")
    next_cursor: str | None = Field(
        default=None,
        serialization_alias="nextCursor",
        description="Pass as `cursor` for the next page. Absent on the last page.",
    )
    total_count: int | None = Field(
        default=None,
        serialization_alias="totalCount",
        description=(
            "Total matching records. Only returned for offset pagination -- counting "
            "the full set defeats the point of cursors."
        ),
    )


class Page[T](BaseModel):
    """A page of results. Every collection endpoint returns this shape.

    One envelope for every list response means a client writes its pagination loop
    once. It is also what lets the Spectral ruleset assert the shape in CI.
    """

    model_config = ConfigDict(populate_by_name=True)

    items: list[T] = Field(description="The records on this page, in sort order.")
    page_info: PageInfo = Field(serialization_alias="pageInfo", description="Pagination metadata.")

    @classmethod
    def of(
        cls,
        items: list[T],
        *,
        limit: int,
        next_cursor: str | None = None,
        total_count: int | None = None,
    ) -> Page[T]:
        """Build a page from a result list."""
        return cls(
            items=items,
            page_info=PageInfo(limit=limit, next_cursor=next_cursor, total_count=total_count),
        )


SortDirection = Literal["asc", "desc"]


@dataclass(frozen=True, slots=True)
class KeysetCursor:
    """The decoded contents of a keyset cursor.

    Keyset, not offset: "rows after (created_at, id)" is stable while rows are being
    inserted, and the database can satisfy it from an index.
    """

    last_sort_value: str
    last_id: str
    direction: SortDirection = "asc"

    def encode(self, codec: CursorCodec) -> str:
        """Serialise through ``codec``."""
        return codec.encode({"k": self.last_sort_value, "i": self.last_id, "d": self.direction})

    @classmethod
    def decode(cls, codec: CursorCodec, cursor: str) -> Self:
        """Parse ``cursor``, raising :class:`ValidationFailed` if it is not ours."""
        payload = codec.decode(cursor)
        try:
            direction = payload["d"]
            if direction not in ("asc", "desc"):
                raise KeyError("d")
            return cls(
                last_sort_value=str(payload["k"]),
                last_id=str(payload["i"]),
                direction=direction,
            )
        except KeyError as exc:
            raise ValidationFailed(
                "The cursor is not valid; request the first page again."
            ) from exc


def build_page[T](
    rows: list[T],
    *,
    params: PageParams,
    codec: CursorCodec,
    sort_key: Any = None,
    total_count: int | None = None,
) -> Page[T]:
    """Turn an over-fetched row list into a :class:`Page`.

    Call the repository with ``limit + 1`` rows: the extra row is how we know there
    is a next page without a second ``COUNT(*)`` query. ``sort_key`` is a callable
    returning ``(sort_value, id)`` for a row, and is required only when cursors are
    in use.
    """
    has_more = len(rows) > params.limit
    visible = rows[: params.limit]

    if params.offset is not None:
        return Page.of(visible, limit=params.limit, total_count=total_count)

    next_cursor: str | None = None
    if has_more and visible:
        if sort_key is None:
            raise ValueError("sort_key is required to build a cursor")
        value, identifier = sort_key(visible[-1])
        next_cursor = KeysetCursor(last_sort_value=str(value), last_id=str(identifier)).encode(
            codec
        )

    return Page.of(visible, limit=params.limit, next_cursor=next_cursor)

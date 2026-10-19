"""Pagination: the cursor, the envelope, and walking a collection end to end.

Doc 02 says this component deserves to be genuinely good. "Genuinely good" means
the tests cover forgery and tampering, not just the happy path.
"""

from __future__ import annotations

import pytest

from integration_platform.errors import ValidationFailed
from integration_platform.pagination import (
    CursorCodec,
    KeysetCursor,
    PageParams,
    build_page,
)


@pytest.fixture
def codec() -> CursorCodec:
    return CursorCodec.from_secret("a-secret-at-least-16-chars")


class TestCursorCodec:
    def test_round_trips(self, codec):
        assert codec.decode(codec.encode({"k": "2026-01-01", "i": "abc"})) == {
            "k": "2026-01-01",
            "i": "abc",
        }

    def test_is_opaque(self, codec):
        """The payload must not be legible, or clients will start parsing it."""
        cursor = codec.encode({"k": "2026-01-01T00:00:00", "i": "order-42"})
        assert "order-42" not in cursor

    def test_rejects_a_tampered_payload(self, codec):
        version, body, signature = codec.encode({"i": "a"}).split(".")
        forged = f"{version}.{body[:-2]}XX.{signature}"
        with pytest.raises(ValidationFailed):
            codec.decode(forged)

    def test_rejects_a_cursor_signed_with_another_key(self, codec):
        """Forging a cursor would otherwise let a caller page into arbitrary keys."""
        other = CursorCodec.from_secret("a-different-secret-16chars")
        with pytest.raises(ValidationFailed):
            codec.decode(other.encode({"i": "a"}))

    @pytest.mark.parametrize("bad", ["", "garbage", "v1.notbase64!!.sig", "v2.YQ.sig"])
    def test_rejects_malformed_cursors(self, codec, bad):
        with pytest.raises(ValidationFailed):
            codec.decode(bad)

    def test_rejection_message_is_identical_for_every_cause(self, codec):
        """Distinguishing 'bad signature' from 'bad base64' tells an attacker how far
        they got. Every rejection says the same thing."""
        messages = set()
        for bad in ["garbage", "v1.notbase64!!.sig", codec.encode({"i": "a"})[:-1] + "x"]:
            with pytest.raises(ValidationFailed) as caught:
                codec.decode(bad)
            messages.add(str(caught.value))
        assert len(messages) == 1

    def test_short_secrets_are_refused(self):
        with pytest.raises(ValueError, match="at least 16"):
            CursorCodec.from_secret("tooshort")

    def test_keyset_round_trip_preserves_direction(self, codec):
        cursor = KeysetCursor("2026-01-01T00:00:00+00:00", "id-1", "desc")
        assert KeysetCursor.decode(codec, cursor.encode(codec)) == cursor


class TestPageParams:
    def test_rejects_cursor_and_offset_together(self):
        with pytest.raises(ValidationFailed):
            PageParams(limit=10, cursor="x", offset=0)

    @pytest.mark.parametrize("limit", [0, -1, 201])
    def test_rejects_limits_outside_the_documented_range(self, limit):
        with pytest.raises(Exception):  # noqa: B017 -- pydantic raises its own type
            PageParams(limit=limit)


class TestBuildPage:
    def test_over_fetched_row_becomes_a_next_cursor_not_an_item(self, codec):
        rows = [{"created_at": f"2026-01-0{i}", "id": str(i)} for i in range(1, 5)]
        page = build_page(
            rows,
            params=PageParams(limit=3),
            codec=codec,
            sort_key=lambda row: (row["created_at"], row["id"]),
        )
        assert len(page.items) == 3
        assert page.page_info.next_cursor is not None

    def test_last_page_has_no_cursor(self, codec):
        rows = [{"created_at": "2026-01-01", "id": "1"}]
        page = build_page(
            rows,
            params=PageParams(limit=3),
            codec=codec,
            sort_key=lambda row: (row["created_at"], row["id"]),
        )
        assert page.page_info.next_cursor is None

    def test_offset_mode_returns_a_total_and_no_cursor(self, codec):
        rows = [{"created_at": "2026-01-01", "id": "1"}]
        page = build_page(rows, params=PageParams(limit=3, offset=0), codec=codec, total_count=9)
        assert page.page_info.total_count == 9
        assert page.page_info.next_cursor is None


class TestPagingOverHttp:
    async def test_walks_the_whole_collection_exactly_once(self, client):
        """The property that matters: every row appears, once, in order."""
        for index in range(7):
            response = await client.post(
                "/v1/customers",
                json={"email": f"user{index}@example.com", "displayName": f"User {index}"},
            )
            assert response.status_code == 201

        seen: list[str] = []
        cursor: str | None = None
        for _ in range(10):  # bounded, so a cursor bug fails rather than hangs
            params = {"limit": 3} | ({"cursor": cursor} if cursor else {})
            page = (await client.get("/v1/customers", params=params)).json()
            seen.extend(item["id"] for item in page["items"])
            cursor = page["pageInfo"].get("nextCursor")
            if not cursor:
                break

        assert cursor is None
        assert len(seen) == 7
        assert len(set(seen)) == 7

    async def test_envelope_shape_is_the_shared_one(self, client, seeded):
        page = (await client.get("/v1/customers", params={"limit": 1})).json()
        assert set(page) == {"items", "pageInfo"}
        assert page["pageInfo"]["limit"] == 1

    async def test_offset_mode_reports_a_total(self, client, seeded):
        page = (await client.get("/v1/customers", params={"offset": 0, "limit": 5})).json()
        assert page["pageInfo"]["totalCount"] == 1

    async def test_sort_cannot_change_mid_walk(self, client, seeded):
        """Changing the sort with a cursor in hand would silently skip or repeat rows."""
        for _ in range(3):
            await client.post("/v1/orders", json={"customerId": seeded["customer_id"]})
        first = (await client.get("/v1/orders", params={"limit": 1})).json()
        cursor = first["pageInfo"]["nextCursor"]

        response = await client.get(
            "/v1/orders", params={"limit": 1, "cursor": cursor, "sort": "-createdAt"}
        )
        assert response.status_code == 422
        assert "sort order cannot change" in response.json()["detail"]

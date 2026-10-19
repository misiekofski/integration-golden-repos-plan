"""Correlation ID propagation.

Doc 01 section 5: "Correlation ID propagation is the thing that makes Day 3 land.
Build it properly." These tests are what "properly" means, and the carrier tests in
particular are the REST-to-ETL hop in miniature.
"""

from __future__ import annotations

import pytest
from opentelemetry import trace

from integration_platform.observability import (
    CORRELATION_ID_HEADER,
    configure_tracing,
    correlation_context,
    correlation_id_from_carrier,
    correlation_id_from_scope,
    extract_context,
    get_correlation_id,
    get_tracer,
    inject_context,
    new_correlation_id,
    sanitise_correlation_id,
)


class TestSanitising:
    @pytest.mark.parametrize("value", ["abc-123", "A_b.c:d-e", "x" * 128])
    def test_accepts_well_formed_ids(self, value):
        assert sanitise_correlation_id(value) == value

    @pytest.mark.parametrize(
        "value",
        [
            None,
            "",
            "   ",
            "x" * 129,
            "has space",
            "semi;colon",
            "new" + chr(10) + "line",
            "nul" + chr(0) + "byte",
            "<script>",
        ],
    )
    def test_rejects_everything_else(self, value):
        """It lands in every log line and in a response header. Validate it."""
        assert sanitise_correlation_id(value) is None

    def test_strips_surrounding_whitespace(self):
        assert sanitise_correlation_id("  abc  ") == "abc"


class TestContext:
    def test_is_unset_outside_a_context(self):
        assert get_correlation_id() is None

    def test_binds_and_restores(self):
        with correlation_context("outer-1"):
            assert get_correlation_id() == "outer-1"
            with correlation_context("inner-2"):
                assert get_correlation_id() == "inner-2"
            assert get_correlation_id() == "outer-1"
        assert get_correlation_id() is None

    def test_mints_one_when_given_nothing(self):
        with correlation_context() as correlation_id:
            assert correlation_id
            assert get_correlation_id() == correlation_id

    def test_mints_one_when_given_something_hostile(self):
        with correlation_context("not a valid id") as correlation_id:
            assert correlation_id != "not a valid id"

    def test_new_ids_are_unique(self):
        assert len({new_correlation_id() for _ in range(100)}) == 100


class TestCarriers:
    """A carrier is anything dict-shaped: HTTP headers, blob metadata, queue
    message properties. This is the mechanism the ETL hop rides on."""

    def test_explicit_header_wins(self):
        assert correlation_id_from_carrier({CORRELATION_ID_HEADER: "explicit"}) == "explicit"

    def test_header_lookup_is_case_insensitive(self):
        assert correlation_id_from_carrier({"X-Correlation-Id": "mixed-case"}) == "mixed-case"

    def test_derives_an_id_from_traceparent_when_there_is_no_header(self):
        """A caller that speaks only W3C still gets a stable, joinable ID."""
        trace_id = "4bf92f3577b34da6a3ce929d0e0e4736"
        carrier = {"traceparent": f"00-{trace_id}-00f067aa0ba902b7-01"}
        assert correlation_id_from_carrier(carrier) == trace_id

    def test_ignores_an_all_zero_trace_id(self):
        carrier = {"traceparent": "00-" + "0" * 32 + "-00f067aa0ba902b7-01"}
        assert correlation_id_from_carrier(carrier) is None

    def test_rejects_a_hostile_header_rather_than_passing_it_on(self):
        assert correlation_id_from_carrier({CORRELATION_ID_HEADER: "bad id"}) is None

    def test_returns_none_for_an_empty_carrier(self):
        assert correlation_id_from_carrier({}) is None

    def test_round_trips_a_trace_across_a_protocol_hop(self):
        """Write to a carrier here, read it back there, same trace.

        This is the whole Day 3 demo, compressed: the producer injects into blob
        metadata, the consumer extracts, and one trace spans both.
        """
        configure_tracing(service="test", env="local")
        tracer = get_tracer(__name__)

        carrier: dict[str, str] = {}
        with correlation_context("hop-123"), tracer.start_as_current_span("produce") as producer:
            inject_context(carrier)
            producer_trace_id = producer.get_span_context().trace_id

        assert "traceparent" in carrier
        assert carrier[CORRELATION_ID_HEADER] == "hop-123"

        parent = extract_context(carrier)
        with tracer.start_as_current_span("consume", context=parent) as consumer:
            assert consumer.get_span_context().trace_id == producer_trace_id

    def test_extraction_is_case_insensitive(self):
        """Blob metadata and queue properties do not preserve header casing."""
        configure_tracing(service="test", env="local")
        tracer = get_tracer(__name__)
        carrier: dict[str, str] = {}
        with tracer.start_as_current_span("produce") as producer:
            inject_context(carrier)
            expected = producer.get_span_context().trace_id

        shouted = {key.upper(): value for key, value in carrier.items()}
        with tracer.start_as_current_span("consume", context=extract_context(shouted)) as consumer:
            assert consumer.get_span_context().trace_id == expected

    def test_injecting_outside_a_span_writes_no_traceparent(self):
        """There is no trace to continue, so inventing a parent would be a lie."""
        carrier: dict[str, str] = {}
        with correlation_context("only-the-id"):
            inject_context(carrier)
        assert carrier[CORRELATION_ID_HEADER] == "only-the-id"


class TestScopeFallback:
    def test_reads_the_id_the_middleware_stashed(self):
        assert correlation_id_from_scope({"state": {"correlation_id": "abc"}}) == "abc"

    @pytest.mark.parametrize("scope", [{}, {"state": {}}, {"state": "not-a-dict"}])
    def test_returns_none_when_there_is_nothing_to_read(self, scope):
        assert correlation_id_from_scope(scope) is None


def test_tracer_provider_is_installed_once_configured():
    configure_tracing(service="test", env="local")
    assert trace.get_tracer_provider() is not None

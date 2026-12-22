"""Day 3 tools must show what Labs 6 to 8 say they show. Run before every delivery."""

import importlib
import json
import sys
from pathlib import Path

import pytest

DAY3 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DAY3 / "flowlab"))
sys.path.insert(0, str(DAY3 / "tracing"))

flow = importlib.import_module("flow")


def run(scenario, **opts):
    return flow.Sim(scenario, flow.Options(**opts)).run()


def test_today_loses_events_in_an_outage_and_posts_duplicates():
    assert run("sap-outage", mode="direct", code="solution")["lost"] > 50
    assert run("duplicates", mode="direct", code="solution")["duplicate"] > 10
    assert run("burst", mode="direct", code="solution")["lost"] > 500


@pytest.mark.parametrize("scenario", ["calm", "sap-outage", "duplicates", "bad-payload", "burst"])
def test_reference_queue_design_loses_nothing_and_posts_once(scenario):
    rep = run(scenario, mode="queue", code="solution")
    assert (rep["lost"], rep["duplicate"], rep["poison"], rep["waiting"]) == (0, 0, 0, 0)


def test_bad_payloads_are_rejected_at_the_door():
    rep = run("bad-payload", mode="queue", code="solution")
    assert rep["rejected"] == 5 and rep["http"].get(400) == 5


def test_deploy_gap_needs_caller_retries_not_just_a_queue():
    assert run("deploy", mode="queue", code="solution")["lost"] > 0
    assert run("deploy", mode="queue", code="solution", parsable_retries=3)["lost"] == 0


def test_scale_limit_protects_sap():
    default = run("burst", mode="queue", code="solution")
    limited = run("burst", mode="queue", code="solution", max_instances=1)
    assert default["sap_rejected_calls"] > 0
    assert limited["sap_rejected_calls"] == 0 and limited["sap_peak_calls_per_s"] <= 20


def test_naive_processor_poisons_and_replay_recovers():
    assert run("sap-outage", mode="queue", code="naive")["poison"] > 0
    rep = run("sap-outage", mode="queue", code="naive", replay_at=5000)
    assert rep["poison"] == 0 and rep["posted"] == 200


def test_starter_reports_unfinished_code():
    sim = flow.Sim("calm", flow.Options(mode="queue", code="starter"))
    sim.run()
    assert sim.not_implemented and "accept()" in sim.not_implemented


def test_shipments_naive_is_wrong_and_reference_is_right():
    naive = run("shipments", code="starter")
    assert naive["carrier_wrong"] > 0 and naive["carrier_missing"] > 0
    ref = run("shipments", code="solution")
    assert (ref["carrier_correct"], ref["carrier_wrong"], ref["carrier_missing"]) == (60, 0, 0)


def test_slo_counts_late_events_as_bad(tmp_path):
    sim = flow.Sim("sap-outage", flow.Options(mode="queue", code="solution"))
    sim.run()
    out = tmp_path / "events.jsonl"
    out.write_text("".join(json.dumps(ev) + "\n" for ev in sim.events.values()), encoding="utf-8")
    strict = flow.slo(out, 99.5, 300, 3600)
    relaxed = flow.slo(out, 99.5, 3600, 3600)
    assert strict["sli_pct"] < 90 < relaxed["sli_pct"] == 100.0


def test_tracer_as_is_fragments_and_solution_joins_the_trace():
    pytest.importorskip("opentelemetry.sdk")
    demo = importlib.import_module("demo")
    as_is = demo.run("as_is", events=2)
    assert as_is["traces"] == 4 and as_is["log_records"] == 0
    solution = demo.run("solution", events=2)
    assert solution["traces"] == 2 and solution["spans_per_trace"] == [5]
    assert solution["log_records_with_trace_id"] == solution["log_records"] == 8

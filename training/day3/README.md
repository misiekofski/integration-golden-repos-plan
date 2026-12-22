# Day 3: Run and evolve (observability, reliability, platform choice)

**Goal of the day:** one trace per business event from Parsable to SAP, SLOs per integration
flow, a reliable intake pattern proven with numbers, and an evidence-based answer to *"should
this still be Azure Functions?"*. PO and functional leads join for the 16:00 closing.

| Time | Session | Material |
|---|---|---|
| 09:00–09:15 | Recap | Day 2 ADRs |
| 09:15–10:15 | Their tracing today vs what it should be | `tracing/as_is/`, deck |
| 10:15–12:15 | **Lab 6**: one trace across the flow | [`lab6-tracing.md`](lab6-tracing.md), `tracing/` |
| 12:15–13:15 | Lunch | |
| 13:15–13:50 | Signals that matter + **Lab 7**: SLI and burn-rate alert | [`lab7-slo.md`](lab7-slo.md) |
| 13:50–15:00 | Retries, DLQ, replay + **Lab 8** | [`lab8-reliable-intake.md`](lab8-reliable-intake.md), `flowlab/` |
| 15:00–15:15 | Break | |
| 15:15–16:00 | "Does it have to be Azure Functions?" Pattern per flow, then score platforms | [`adr-004-compute-platform.md`](adr-004-compute-platform.md) |
| 16:00–17:00 | Closing with PO + leads: 90-day roadmap | [`roadmap-90-days.md`](roadmap-90-days.md) |

Slides: [`slides/`](slides/) (19 slides, speaker notes on each; rendered with the other decks on Pages).

Lab 8 needs 70 minutes. If Lab 7 runs long, do Lab 8 Parts A–C and leave D, E and the stretch
for the trainer demo.

## Setup

- Lab 7 and Lab 8: standard-library Python, same as Days 1–2.
- Lab 6: the OpenTelemetry SDK. `uv run python ...` from the repo root has it. Otherwise
  `pip install opentelemetry-sdk`.
- Optional: Docker for a local Jaeger, or a New Relic ingest key, to see the Lab 6 traces in a UI.

## Tools

| Tool / file | What it does | Used in |
|---|---|---|
| `tracing/demo.py` | Runs two TM handlers with the as-is, starter or solution tracer; prints the waterfall, log records, summary | Lab 6 |
| `tracing/{as_is,starter,solution}/new_relic_tracer.py` | Today's tracer (stand-in), your OTel version, the reference | Lab 6 |
| `flowlab/flow.py run` | Simulates Parsable → TM → SAP on a clock: SAP outage, duplicates, bad payloads, deploy, burst, shipments. Counts lost / duplicate / poison per event | Lab 8 |
| `flowlab/flow.py slo` | SLI, error budget and burn rate from a run's events | Lab 7 |
| `flowlab/{starter,naive,solution}/tm_flow/` | Flow code: yours, a typical first version, the reference | Lab 8 |
| `flowlab/azure_adapter/function_app.py` | The same flow code on real Functions + Storage (reference, not run) | Lab 8 debrief |

## Trainer checklist

- [ ] `uv run pytest training/day3/tests -q` passes on the delivery laptop.
- [ ] Their real `new_relic_tracer` (pre-work). If they shared it, swap it into `tracing/as_is/`
      and adjust the starter's signature before the day.
- [ ] A New Relic account or ingest key for the live Lab 6 export (optional), and their
      current alert list for the Lab 7 debrief.
- [ ] Answers to open questions 10 (Parsable retries) and 12–14 (shipment keys, carrier
      changes, reconciliation query, peak load), for Lab 8 and the ADR-004 workshop.
- [ ] Weights for the ADR-004 scoring agreed with the PO before 15:15.

## What participants leave with

1. An OTel-based `new_relic_tracer` with the same API, and one trace per business event.
2. Their first SLO per flow, the NRQL, and a burn-rate alert design.
3. A reliable intake (queue, backoff, idempotency, poison, replay) proven against six scenarios.
4. ADR-004 (pattern per flow + platform) and the 90-day roadmap with owners.

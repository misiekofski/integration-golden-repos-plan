# Lab 6: One trace across the flow (2 h, in pairs)

**Goal:** rebuild `new_relic_tracer` on OpenTelemetry **without changing its public API**, so
the ~70 functions keep working, and get one trace per business event from Parsable through the
queue to SAP, with logs that carry the trace id.

**Answers their asks:** "see logs", "debug environments", and making New Relic (the place they
chose for logs) work for them instead of against them.

## Setup

The demo needs the OpenTelemetry SDK. From the root of this repo:

```powershell
uv run python training/day3/tracing/demo.py --tracer as_is
```

(Without `uv`: `pip install opentelemetry-sdk`, then `python training/day3/tracing/demo.py ...`.)

| File | What it is |
|---|---|
| `tracing/as_is/new_relic_tracer.py` | Stand-in for today's tracer: one span per call, a new trace every time, log lines as span attributes. **Swap in their real one if they shared it.** |
| `tracing/starter/new_relic_tracer.py` | Same API, OpenTelemetry inside, four TODOs. Yours. |
| `tracing/solution/new_relic_tracer.py` | Reference. |
| `tracing/demo.py` | Two TM handlers (HTTP intake, queue processor), written once, run with whichever tracer you choose. Prints the waterfall, the log records and a summary. |

## Part A: read today's telemetry (15 min)

Run `--tracer as_is` and answer from the output only:

1. A plant says task T10002 never reached SAP. Which spans belong to T10002? How do you know?
2. How long did T10002 take from Parsable to SAP?
3. Was the slow part Blob, Solace/SAP or our code?
4. What would New Relic Logs contain? (Look at "Log records".)

The summary says it: 2 events gave **4 traces of 1 span**, and **0 log records**. Every log line
is an attribute of a span, so it only arrives when the span ends, it's cut at the attribute size
limit, and you can't search by task id.

## Part B: same API, OpenTelemetry inside (60 min, code)

Work in `tracing/starter/new_relic_tracer.py`. After each TODO run
`uv run python training/day3/tracing/demo.py --tracer starter` and watch the summary:

| TODO | What | Summary should show |
|---|---|---|
| 1 | Continue the caller's trace: extract `traceparent` from `carrier(...)` | `traces` = number of events (after TODO 4 too) |
| 2 | Logs in context: a `logging.Filter` that stamps `trace_id`/`span_id`; business keys as span attributes | `log_records_with_trace_id` = `log_records`; `searchable_task_id_on_spans` > 0 |
| 3 | `outbound(system, operation)`: a CLIENT child span per call | `spans_per_trace` = [5] |
| 4 | `inject(carrier)`: write the context into the queue message | `traces` = 2 for 2 events |

Rules: don't change `demo.py`'s handlers. The handlers stand in for their 70 functions. If
your change needs them changed, the API isn't backwards compatible.

## Part C: what goes where in New Relic (20 min, discussion + demo)

- **Spans** for timing and the path: one trace per business event, a child span per outbound
  call, semantic attributes (`peer.service`, `messaging.system`), business keys
  (`parsable.task_id`, `sap.doc_no`, `plant`) as attributes for search.
- **Logs** as logs, with `trace.id`/`span.id`: New Relic links them to the trace (logs in
  context). Payloads go to Blob, and only the blob name goes into the log.
- **One backend of record:** New Relic via OTLP. App Insights only where the platform needs it,
  so they don't pay for and search in two places.
- **Sampling:** at about 10 executions a minute in Prod, keep 100%. Cut noise (timers on Dev) instead.

Optional live export (trainer laptop):

```powershell
# local Jaeger (Docker):  docker run -p 16686:16686 -p 4318:4318 jaegertracing/all-in-one
$env:OTEL_EXPORTER_OTLP_ENDPOINT = "http://localhost:4318"
# New Relic instead (EU region, verify endpoint and header for their account):
# $env:OTEL_EXPORTER_OTLP_ENDPOINT = "https://otlp.eu01.nr-data.net:4318"
# $env:OTEL_EXPORTER_OTLP_HEADERS  = "api-key=<ingest license key>"
uv run --with opentelemetry-exporter-otlp-proto-http python training/day3/tracing/demo.py --tracer solution
```

## Stretch

- Span **links** instead of parent/child for a replay from the ops console: the replay is a new
  trace that links to the original. Why is that better than continuing the old trace hours later?
- Fan-out: one Databricks batch made of 500 task events. One trace or 500? (Links again.)

## Debrief

1. Rolling this out: which file changes, which of the 70 functions change (none), and which
   ones should adopt `outbound`/`inject` first? (The ones on the Parsable → SAP path.)
2. What do you stop doing in New Relic once this is in, and which dashboard or alert breaks?

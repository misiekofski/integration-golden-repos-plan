"""Lab 6 demo: one Parsable event through intake → queue → processor → SAP, traced.

The two handlers below are written ONCE and stay the same whichever tracer you plug in, just
like their ~70 functions:

    python demo.py --tracer as_is      # today: one span per call, logs inside spans, 2 traces
    python demo.py --tracer starter    # your work in starter/new_relic_tracer.py
    python demo.py --tracer solution   # one trace, child spans per outbound call, logs in context

Needs the OpenTelemetry SDK (``uv run python demo.py`` from the repo, or
``pip install opentelemetry-sdk``). To see it in Jaeger or New Relic as well, set
``OTEL_EXPORTER_OTLP_ENDPOINT`` (and ``OTEL_EXPORTER_OTLP_HEADERS``) and install
``opentelemetry-exporter-otlp-proto-http``.
"""

from __future__ import annotations

import argparse
import contextlib
import importlib.util
import json
import logging
import os
import sys
import time
from collections import defaultdict
from collections.abc import Callable, Iterator
from pathlib import Path
from types import ModuleType
from typing import Any

from opentelemetry import trace
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import ReadableSpan, TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from opentelemetry.trace import SpanKind

HERE = Path(__file__).resolve().parent
EXPORTER = InMemorySpanExporter()
LOG_LINES: list[dict[str, object]] = []


_READY: list[bool] = []


def _setup() -> None:
    if _READY:
        return
    _READY.append(True)
    current = trace.get_tracer_provider()
    if isinstance(current, TracerProvider):  # someone (e.g. another test) set one already
        current.add_span_processor(SimpleSpanProcessor(EXPORTER))
    else:
        provider = TracerProvider(
            resource=Resource.create({"service.name": "tm-function-app", "service.version": "lab6"})
        )
        provider.add_span_processor(SimpleSpanProcessor(EXPORTER))
        if os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT"):
            from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
            from opentelemetry.sdk.trace.export import BatchSpanProcessor

            provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter()))
        trace.set_tracer_provider(provider)

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            LOG_LINES.append(
                {
                    "message": record.getMessage(),
                    "trace.id": getattr(record, "trace_id", ""),
                    "span.id": getattr(record, "span_id", ""),
                }
            )

    tm = logging.getLogger("tm")
    tm.setLevel(logging.INFO)
    tm.addHandler(Collect())
    tm.propagate = False


def load_tracer(name: str) -> ModuleType:
    """Import ``<name>/new_relic_tracer.py`` under a unique module name."""
    path = HERE / name / "new_relic_tracer.py"
    spec = importlib.util.spec_from_file_location(f"tm_tracer_{name}", path)
    if spec is None or spec.loader is None:
        sys.exit(f"cannot load {path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ----------------------------------------------------------------------------- the TM code


def build_flow(
    t: ModuleType,
) -> tuple[Callable[..., Any], Callable[..., Any], list[dict[str, Any]]]:
    """The two Function handlers, decorated with whatever tracer ``t`` is."""
    queue: list[dict[str, Any]] = []

    @contextlib.contextmanager
    def no_span(*_: object, **__: object) -> Iterator[None]:
        yield None

    outbound = getattr(t, "outbound", no_span)  # new, optional helpers: absent in as_is
    inject = getattr(t, "inject", lambda carrier: carrier)

    def consumer(name: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
        try:
            return t.new_relic_tracer(
                name, kind=SpanKind.CONSUMER, carrier=lambda m: m["properties"]
            )
        except TypeError:  # the old decorator only takes a name
            return t.new_relic_tracer(name)

    @t.new_relic_tracer("POST /api/parsable/task-events")
    def intake(request: dict[str, Any]) -> int:
        body = request["body"]
        t.tracer_log(
            "task event received",
            **{"parsable.task_id": body["taskId"], "plant": body["plantCode"]},
        )
        with outbound("blob", "put payload", **{"blob.name": f"parsable/{body['taskId']}.json"}):
            time.sleep(0.002)
        queue.append({"body": {"key": body["taskId"]}, "properties": inject({})})
        t.tracer_log("enqueued", **{"parsable.task_id": body["taskId"]})
        return 202

    @consumer("process parsable-task-events")
    def process(message: dict[str, Any]) -> None:
        key = message["body"]["key"]
        t.tracer_log("processing", **{"parsable.task_id": key})
        with outbound("blob", "get payload"):
            time.sleep(0.001)
        with outbound("sap", "post task status", **{"messaging.system": "solace"}):
            time.sleep(0.005)
        t.tracer_log("posted to SAP", **{"parsable.task_id": key, "sap.doc_no": "80001234"})

    return intake, process, queue


# ----------------------------------------------------------------------------- report


def run(tracer: str, events: int = 2) -> dict[str, object]:
    """Send ``events`` Parsable events through the flow and summarise the telemetry."""
    _setup()
    EXPORTER.clear()
    LOG_LINES.clear()
    intake, process, queue = build_flow(load_tracer(tracer))
    for i in range(events):
        intake({"headers": {}, "body": {"taskId": f"T{10001 + i}", "plantCode": "NL01"}})
    while queue:
        process(queue.pop(0))

    spans = list(EXPORTER.get_finished_spans())
    traces: dict[int, list[ReadableSpan]] = defaultdict(list)
    for span in spans:
        traces[span.context.trace_id].append(span)
    span_trace_ids = {f"{tid:032x}" for tid in traces}
    return {
        "tracer": tracer,
        "events": events,
        "traces": len(traces),
        "spans": len(spans),
        "spans_per_trace": sorted({len(v) for v in traces.values()}),
        "log_lines_as_span_attributes": sum(
            1 for s in spans for k in (s.attributes or {}) if k.startswith("log.")
        ),
        "log_records": len(LOG_LINES),
        "log_records_with_trace_id": sum(1 for r in LOG_LINES if r["trace.id"] in span_trace_ids),
        "searchable_task_id_on_spans": sum(
            1 for s in spans if "parsable.task_id" in (s.attributes or {})
        ),
        "_traces": traces,
    }


def print_waterfall(traces: dict[int, list[ReadableSpan]]) -> None:
    """Print each trace as an indented tree with durations."""
    for trace_id, spans in traces.items():
        print(f"\ntrace {trace_id:032x}  ({len(spans)} span{'s' if len(spans) != 1 else ''})")
        by_parent: dict[int | None, list[ReadableSpan]] = defaultdict(list)
        ids = {s.context.span_id for s in spans}
        for s in spans:
            parent = s.parent.span_id if s.parent and s.parent.span_id in ids else None
            by_parent[parent].append(s)

        def walk(parent: int | None, depth: int, tree: dict = by_parent) -> None:
            for s in sorted(tree.get(parent, []), key=lambda x: x.start_time or 0):
                ms = ((s.end_time or 0) - (s.start_time or 0)) / 1e6
                attrs = {k: v for k, v in (s.attributes or {}).items() if not k.startswith("faas.")}
                print(f"  {'  ' * depth}{s.name:<40} {ms:6.1f} ms  {json.dumps(attrs)[:90]}")
                walk(s.context.span_id, depth + 1)

        walk(None, 0)


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--tracer", choices=["as_is", "starter", "solution"], default="as_is")
    parser.add_argument("--events", type=int, default=2)
    a = parser.parse_args()
    result = run(a.tracer, a.events)
    print_waterfall(result.pop("_traces"))  # type: ignore[arg-type]
    print("\nLog records (what New Relic Logs would receive):")
    for line in LOG_LINES:
        print(f"  {json.dumps(line)}")
    print("\nSummary:")
    for k, v in result.items():
        print(f"  {k:<32} {v}")
    print()


if __name__ == "__main__":
    main()

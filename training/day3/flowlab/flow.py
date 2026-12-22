"""Reliable-intake simulator for Lab 8 (and the data for Lab 7). Standard library only.

It replays a day in the life of the Parsable → TM → SAP flow on a simulated clock (one tick =
one second) and counts what happened to every business event: posted once, posted twice,
lost, rejected, in the poison queue, still waiting. Your code in ``tm_flow/`` does the work;
the simulator plays Parsable, SAP (via Solace), Blob, Storage Queue, Table Storage and the
Functions queue-trigger runtime (batch size, scale-out, visibility timeout, maxDequeueCount,
poison queue).

Usage::

    python flow.py run sap-outage --mode direct                 # today: HTTP → SAP while Parsable waits
    python flow.py run sap-outage --mode queue --code solution  # accept → store → enqueue → process
    python flow.py run burst --mode queue --max-instances 1     # protect SAP with a scale limit
    python flow.py run bad-payload --mode queue --replay-at 5000   # ops console re-enqueues poison
    python flow.py run shipments --code solution                # stretch: order, parking, reconciliation
    python flow.py run sap-outage --mode queue --out events.jsonl ; python flow.py slo events.jsonl

Scenarios: calm, sap-outage, duplicates, bad-payload, deploy, burst, shipments.
"""

from __future__ import annotations

import argparse
import importlib
import json
import math
import random
import sys
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from types import ModuleType, SimpleNamespace

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from flowlab_api import RetryLater, SapUnavailable  # noqa: E402

SCENARIOS: dict[str, dict[str, object]] = {
    "calm": {"events": 200, "span": 3600},
    "sap-outage": {"events": 200, "span": 3600, "sap_down": [(600, 1800)]},
    "duplicates": {"events": 200, "span": 3600, "dup_rate": 0.1},
    "bad-payload": {"events": 200, "span": 3600, "bad": 5},
    "deploy": {"events": 200, "span": 3600, "app_down": [(1200, 1260)]},
    "burst": {"events": 2000, "span": 60, "sap_capacity": 20, "duration": 3600},
    "shipments": {"orders": 60, "span": 3600, "missed": 3, "swap_rate": 0.2, "duration": 4 * 3600},
}
PLANTS = ["NL01", "NL02", "PL03", "MX04", "VN05"]
CARRIERS = ["DHL", "FedEx", "DSV", "Kuehne+Nagel"]


# ----------------------------------------------------------------------------- fakes


class Blob:
    """Blob Storage: name -> bytes."""

    def __init__(self) -> None:
        """Start empty."""
        self.items: dict[str, bytes] = {}

    def put(self, name: str, data: bytes) -> None:
        """Store ``data`` under ``name`` (overwrite)."""
        self.items[name] = data

    def get(self, name: str) -> bytes:
        """Return the blob or raise KeyError."""
        return self.items[name]


@dataclass
class Message:
    """A Storage Queue message."""

    id: int
    body: dict[str, object]
    visible_at: int
    dequeue_count: int = 0


class Queue:
    """Storage Queue semantics: invisible while processed, back on failure, poison after N."""

    def __init__(self, clock: Clock) -> None:
        """Bind to the simulated clock."""
        self.clock = clock
        self.messages: list[Message] = []
        self.poison: list[Message] = []
        self._ids = 0

    def send(self, body: dict[str, object], delay_s: int = 0) -> None:
        """Enqueue ``body``; it becomes visible after ``delay_s``."""
        self._ids += 1
        self.messages.append(Message(self._ids, dict(body), self.clock.t + max(0, int(delay_s))))

    def receive(self, n: int) -> list[Message]:
        """Take up to ``n`` visible messages (oldest first)."""
        visible = [m for m in self.messages if m.visible_at <= self.clock.t][:n]
        for m in visible:
            m.dequeue_count += 1
        return visible


class Ledger:
    """Table Storage: one row per business key."""

    def __init__(self) -> None:
        """Start empty."""
        self.rows: dict[str, dict[str, object]] = {}

    def get(self, key: str) -> dict[str, object] | None:
        """Return a copy of the row, or None."""
        row = self.rows.get(key)
        return dict(row) if row else None

    def insert_if_absent(self, key: str, row: dict[str, object]) -> bool:
        """Insert; return False if the key already exists (conditional insert)."""
        if key in self.rows:
            return False
        self.rows[key] = dict(row)
        return True

    def update(self, key: str, **fields: object) -> None:
        """Merge ``fields`` into the row (create it if missing)."""
        self.rows.setdefault(key, {}).update(fields)


@dataclass
class Clock:
    """Simulated time in seconds."""

    t: int = 0


@dataclass
class Sap:
    """SAP behind Solace: down windows, a capacity per second, and a record of postings."""

    clock: Clock
    down: list[tuple[int, int]]
    capacity: int
    postings: dict[str, list[int]] = field(default_factory=lambda: defaultdict(list))
    rejected: int = 0
    peak: int = 0
    on_post: object = None
    _tick: int = -1
    _calls: int = 0

    def post(self, doc: dict[str, object]) -> str:
        """Create a document in SAP. Raises SapUnavailable when down or over capacity."""
        if self._tick != self.clock.t:
            self._tick, self._calls = self.clock.t, 0
        self._calls += 1
        self.peak = max(self.peak, self._calls)
        if any(a <= self.clock.t < b for a, b in self.down):
            self.rejected += 1
            raise SapUnavailable("SAP unavailable (maintenance)")
        if self._calls > self.capacity:
            self.rejected += 1
            raise SapUnavailable("SAP busy: too many parallel calls")
        key = str(doc["key"])
        self.postings[key].append(self.clock.t)
        if callable(self.on_post):
            self.on_post(doc)
        return f"SAP-{80000000 + len(self.postings)}"


class Parsable:
    """What the site sees in Parsable: latest fields per key, plus the history."""

    def __init__(self, clock: Clock) -> None:
        """Bind to the clock."""
        self.clock = clock
        self.state: dict[str, dict[str, object]] = defaultdict(dict)
        self.history: dict[str, list[dict[str, object]]] = defaultdict(list)

    def update(self, key: str, **fields: object) -> None:
        """Overwrite fields on the Parsable item ``key``."""
        self.state[key].update(fields)
        self.history[key].append({"at": self.clock.t, **fields})


# ----------------------------------------------------------------------------- code loading


def load_code(code: str) -> dict[str, ModuleType]:
    """Import tm_flow from flowlab/starter, flowlab/solution or a path."""
    root = HERE / code if code in {"starter", "solution", "naive"} else Path(code).resolve()
    if not (root / "tm_flow").is_dir():
        sys.exit(f"no tm_flow/ package in {root}")
    for name in [m for m in sys.modules if m == "tm_flow" or m.startswith("tm_flow.")]:
        del sys.modules[name]
    sys.path.insert(0, str(root))
    try:
        return {
            name: importlib.import_module(f"tm_flow.{name}")
            for name in ("direct", "intake", "processor", "shipment")
        }
    finally:
        sys.path.remove(str(root))


# ----------------------------------------------------------------------------- simulation


@dataclass
class Options:
    """Knobs a participant can turn (mirrors host.json / app settings)."""

    mode: str = "queue"
    code: str = "solution"
    batch: int = 16  # host.json queues.batchSize
    max_instances: int = 20  # functionAppScaleLimit
    visibility: int = 0  # host.json queues.visibilityTimeout (s)
    max_dequeue: int = 5  # host.json queues.maxDequeueCount
    parsable_retries: int = 0  # does Parsable retry a failed webhook? (verify)
    replay_at: int | None = None  # ops console re-enqueues the poison queue at this time
    reconcile_every: int = 900
    seed: int = 7
    verbose: bool = False


class Sim:
    """One scenario run."""

    def __init__(self, scenario: str, opts: Options) -> None:
        """Build the world for ``scenario``."""
        self.name = scenario
        self.cfg = {"duration": 7200, "sap_capacity": 50, **SCENARIOS[scenario]}
        self.opts = opts
        self.rng = random.Random(opts.seed)  # noqa: S311 - simulation, not crypto
        self.clock = Clock()
        self.blob = Blob()
        self.queue = Queue(self.clock)
        self.ledger = Ledger()
        self.sap = Sap(
            self.clock, list(self.cfg.get("sap_down", [])), int(self.cfg["sap_capacity"])
        )
        self.parsable = Parsable(self.clock)
        self.logs: list[str] = []
        self.code = load_code(opts.code)
        self.ctx = SimpleNamespace(
            blob=self.blob,
            queue=self.queue,
            ledger=self.ledger,
            sap=self.sap,
            parsable=self.parsable,
            now=lambda: self.clock.t,
            log=self._log,
        )
        self.deliveries: dict[int, list[tuple[dict[str, object], int]]] = defaultdict(list)
        self.events: dict[str, dict[str, object]] = {}
        self.http: dict[int, int] = defaultdict(int)
        self.not_implemented: str | None = None

    def _log(self, message: str, **fields: object) -> None:
        self.logs.append(f"t={self.clock.t:>5} {message} {fields}")

    # -- workload -----------------------------------------------------------------

    def _schedule(self, at: int, payload: dict[str, object]) -> None:
        self.deliveries[at].append((payload, self.opts.parsable_retries))

    def make_task_events(self) -> None:
        """Parsable task events spread over the span; some duplicated or malformed."""
        n, span = int(self.cfg["events"]), int(self.cfg["span"])
        bad = set(self.rng.sample(range(n), int(self.cfg.get("bad", 0))))
        for i in range(n):
            at = (i * span) // n
            event: dict[str, object] = {
                "taskId": f"T{10000 + i}",
                "plantCode": self.rng.choice(PLANTS),
                "status": "done",
                "revision": 1,
            }
            if i in bad:
                event.pop("plantCode")
            key = f"parsable:{event['taskId']}:1"
            self.events[key] = {"key": key, "sent_at": at, "bad": i in bad}
            self._schedule(at, event)
            if self.rng.random() < float(self.cfg.get("dup_rate", 0)):
                self._schedule(at + self.rng.randint(1, 30), dict(event))

    def make_shipments(self) -> None:
        """Ready-to-ship webhooks; SAP answers with carrier bookings, some revised or redelivered."""
        n, span = int(self.cfg["orders"]), int(self.cfg["span"])
        missed = set(self.rng.sample(range(n), int(self.cfg.get("missed", 0))))
        self.ready_in_parsable: list[str] = []
        self.expected_carrier: dict[str, str] = {}
        self.carrier_plan: dict[str, list[tuple[int, dict[str, object]]]] = {}
        for i in range(n):
            order = f"PO{4500000 + i}"
            at = (i * span) // n
            self.ready_in_parsable.append(order)  # what a "ready since T" query to Parsable returns
            booked_after = self.rng.randint(120, 1800)
            first = self.rng.choice(CARRIERS)
            plan = [(booked_after, {"carrier": first, "revision": 1})]
            if self.rng.random() < float(self.cfg.get("swap_rate", 0)):
                # Logistics changes the carrier; revision 2 overtakes revision 1 on the way.
                second = self.rng.choice([c for c in CARRIERS if c != first])
                plan = [
                    (booked_after + 20, plan[0][1]),
                    (booked_after, {"carrier": second, "revision": 2}),
                ]
            elif self.rng.random() < 0.2:
                plan.append((booked_after + 5, plan[0][1]))  # Solace redelivers the same message
            self.expected_carrier[order] = str(
                max(plan, key=lambda p: p[1]["revision"])[1]["carrier"]
            )
            self.carrier_plan[order] = plan
            self.events[order] = {
                "key": order,
                "sent_at": at,
                "bad": False,
                "missed_webhook": i in missed,
            }
            if i not in missed:  # a missed webhook never reaches us: only reconciliation finds it
                self._schedule(
                    at, {"kind": "ready", "order": order, "plantCode": self.rng.choice(PLANTS)}
                )

        def on_post(doc: dict[str, object]) -> None:
            order = str(doc["key"])
            if order in self.carrier_plan and len(self.sap.postings[order]) == 1:
                for delay, fields in self.carrier_plan[order]:
                    payload = {"kind": "carrier", "order": order, **fields}
                    self.deliveries[self.clock.t + delay].append((payload, 10))

        self.sap.on_post = on_post

    # -- the runtime ----------------------------------------------------------------

    def _app_down(self) -> bool:
        return any(a <= self.clock.t < b for a, b in self.cfg.get("app_down", []))  # type: ignore[union-attr]

    def _http(self, payload: dict[str, object], retries_left: int) -> None:
        """Parsable (or Solace RDP) calls our HTTP endpoint."""
        if self._app_down():
            status = 503
        else:
            try:
                if self.name == "shipments":
                    status = self.code["intake"].accept_shipment_event(payload, self.ctx)
                elif self.opts.mode == "direct":
                    status = self.code["direct"].handle_direct(payload, self.ctx)
                else:
                    status = self.code["intake"].accept(payload, self.ctx)
            except NotImplementedError as exc:
                self.not_implemented = str(exc)
                status = 500
            except Exception as exc:
                self._log("http 500", error=repr(exc))
                status = 500
        self.http[status] += 1
        if 400 <= status < 500 and "taskId" in payload:
            key = f"parsable:{payload['taskId']}:{payload.get('revision', 1)}"
            if key in self.events:
                self.events[key]["told_4xx"] = True
        if status >= 500 and retries_left > 0:
            self.deliveries[self.clock.t + 30].append((payload, retries_left - 1))

    def _process_queue(self) -> None:
        if self._app_down():
            return
        backlog = sum(1 for m in self.queue.messages if m.visible_at <= self.clock.t)
        if not backlog:
            return
        instances = min(self.opts.max_instances, math.ceil(backlog / self.opts.batch))
        handler = (
            self.code["shipment"].handle
            if self.name == "shipments"
            else self.code["processor"].process
        )
        for msg in self.queue.receive(instances * self.opts.batch):
            try:
                handler({"body": msg.body, "dequeue_count": msg.dequeue_count}, self.ctx)
                self.queue.messages.remove(msg)
            except RetryLater as later:
                self.queue.messages.remove(msg)
                self.queue.send(later.body, later.seconds)
            except NotImplementedError as exc:
                self.not_implemented = str(exc)
                self._fail(msg)
            except Exception as exc:
                self._log("processing failed", id=msg.id, error=repr(exc))
                self._fail(msg)

    def _fail(self, msg: Message) -> None:
        if msg.dequeue_count >= self.opts.max_dequeue:
            self.queue.messages.remove(msg)
            self.queue.poison.append(msg)
        else:
            msg.visible_at = self.clock.t + self.opts.visibility

    def run(self) -> dict[str, object]:
        """Run the scenario to the end and return the report."""
        (self.make_shipments if self.name == "shipments" else self.make_task_events)()
        for t in range(int(self.cfg["duration"])):
            self.clock.t = t
            for payload, retries in self.deliveries.pop(t, []):
                self._http(payload, retries)
            if self.opts.mode == "queue" or self.name == "shipments":
                self._process_queue()
            if self.opts.replay_at == t:
                for msg in self.queue.poison:
                    self.queue.send(msg.body)
                self._log("ops console: re-enqueued poison", count=len(self.queue.poison))
                self.queue.poison.clear()
            if self.name == "shipments" and t and t % self.opts.reconcile_every == 0:
                reconcile = getattr(self.code["shipment"], "reconcile", None)
                if reconcile:
                    reconcile(self.ctx, self.ready_in_parsable)
        return self.report()

    # -- report ---------------------------------------------------------------------

    def _outcome(self, key: str) -> str:
        posted = len(self.sap.postings.get(key, []))
        if posted > 1:
            return "duplicate"
        if posted == 1:
            return "posted"
        if any(m.body.get("key") == key or m.body.get("order") == key for m in self.queue.poison):
            return "poison"
        if any(m.body.get("key") == key or m.body.get("order") == key for m in self.queue.messages):
            return "waiting"
        return "rejected" if self.events[key].get("told_4xx") else "lost"

    def report(self) -> dict[str, object]:
        """Counts per outcome, delays, SAP pressure."""
        outcomes: dict[str, int] = defaultdict(int)
        delays = []
        for key, ev in self.events.items():
            outcome = self._outcome(key)
            ev["outcome"] = outcome
            outcomes[outcome] += 1
            if self.sap.postings.get(key):
                ev["posted_at"] = self.sap.postings[key][0]
                ev["delay_s"] = ev["posted_at"] - int(ev["sent_at"])  # type: ignore[operator]
                delays.append(ev["delay_s"])
        delays.sort()
        rep: dict[str, object] = {
            "scenario": self.name,
            "mode": "queue" if self.name == "shipments" else self.opts.mode,
            "events": len(self.events),
            **{
                k: outcomes.get(k, 0)
                for k in ("posted", "duplicate", "lost", "rejected", "poison", "waiting")
            },
            "p95_delay_s": delays[int(0.95 * (len(delays) - 1))] if delays else None,
            "max_delay_s": delays[-1] if delays else None,
            "sap_peak_calls_per_s": self.sap.peak,
            "sap_rejected_calls": self.sap.rejected,
            "http": dict(sorted(self.http.items())),
        }
        if self.name == "shipments":
            shown = {
                o: self.parsable.state.get(o, {}).get("carrier") for o in self.expected_carrier
            }
            rep["carrier_correct"] = sum(
                1 for o, c in shown.items() if c == self.expected_carrier[o]
            )
            rep["carrier_wrong"] = sum(
                1 for o, c in shown.items() if c and c != self.expected_carrier[o]
            )
            rep["carrier_missing"] = sum(1 for c in shown.values() if not c)
        return rep


# ----------------------------------------------------------------------------- SLO (Lab 7)


def slo(path: Path, objective: float, within: int, window: int) -> dict[str, object]:
    """Good = posted within ``within`` seconds. Burn rate over sliding windows of ``window``."""
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
    rows = [r for r in rows if r["outcome"] != "rejected"]  # rejected at the door: caller was told

    def good(r: dict[str, object]) -> bool:
        return r["outcome"] in {"posted", "duplicate"} and int(r.get("delay_s", 1e9)) <= within

    total = len(rows)
    sli = 100.0 * sum(good(r) for r in rows) / max(total, 1)
    budget = 100.0 - objective
    worst = 0.0
    end = max((int(r["sent_at"]) for r in rows), default=0)
    for start in range(0, end + 1, 60):
        in_win = [r for r in rows if start <= int(r["sent_at"]) < start + window]
        if in_win:
            bad_pct = 100.0 * sum(not good(r) for r in in_win) / len(in_win)
            worst = max(worst, bad_pct / budget if budget else 0)
    return {
        "events": total,
        "sli_pct": round(sli, 2),
        "objective_pct": objective,
        "error_budget_used_pct": round(100 * (100 - sli) / budget, 1) if budget else None,
        f"worst_burn_rate_{window}s": round(worst, 1),
    }


# ----------------------------------------------------------------------------- CLI


def _print(rep: dict[str, object]) -> None:
    for k, v in rep.items():
        print(f"  {k:<24} {v}")


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("scenario", choices=SCENARIOS)
    r.add_argument("--mode", choices=["direct", "queue"], default="queue")
    r.add_argument(
        "--code",
        default="starter",
        help="starter | naive | solution | path to a folder with tm_flow/",
    )
    r.add_argument("--batch", type=int, default=16)
    r.add_argument("--max-instances", type=int, default=20)
    r.add_argument("--visibility", type=int, default=0)
    r.add_argument("--max-dequeue", type=int, default=5)
    r.add_argument("--parsable-retries", type=int, default=0)
    r.add_argument("--replay-at", type=int, default=None)
    r.add_argument("--out", type=Path, default=None, help="write one JSON line per event (for slo)")
    r.add_argument("--verbose", action="store_true")
    s = sub.add_parser("slo")
    s.add_argument("events", type=Path)
    s.add_argument("--objective", type=float, default=99.5)
    s.add_argument("--within", type=int, default=300, help="seconds from Parsable to SAP")
    s.add_argument("--window", type=int, default=3600)
    a = parser.parse_args()

    if a.cmd == "slo":
        _print(slo(a.events, a.objective, a.within, a.window))
        return

    opts = Options(
        mode=a.mode,
        code=a.code,
        batch=a.batch,
        max_instances=a.max_instances,
        visibility=a.visibility,
        max_dequeue=a.max_dequeue,
        parsable_retries=a.parsable_retries,
        replay_at=a.replay_at,
        verbose=a.verbose,
    )
    sim = Sim(a.scenario, opts)
    rep = sim.run()
    print(f"\nScenario {a.scenario}, mode {rep['mode']}, code {a.code}\n")
    _print(rep)
    if sim.not_implemented:
        print(f"\n  ! Your code is not finished: {sim.not_implemented}")
    if a.verbose:
        print("\n".join(["", *sim.logs[-30:]]))
    if a.out:
        a.out.write_text(
            "".join(json.dumps(ev) + "\n" for ev in sim.events.values()), encoding="utf-8"
        )
        print(f"\n  events written to {a.out}")
    print()


if __name__ == "__main__":
    main()

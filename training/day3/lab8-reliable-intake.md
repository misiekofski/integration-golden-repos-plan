# Lab 8: Reliable intake: retries, DLQ, replay (70 min, in pairs)

**Goal:** turn "Parsable calls a Function that calls SAP" into **Accept → Store → Enqueue →
Process → Dead-letter → Replay**, and prove with numbers that nothing is lost and nothing is
posted twice, during an SAP outage, a deploy, a burst and duplicate webhooks.

**Answers their asks:** retries when a Function fails, a DLQ, and re-running failed work
without searching New Relic. Background: `v3-architecture-options.md` §5.

**Which direction this lab is about:** Parsable → Functions → SAP. Parsable calls a webhook and
nothing sits in front of the Functions, so this is where TM's own queue goes. The other
direction, SAP → Solace → Functions → Parsable, already has a broker that redelivers: Solace
pushes over a REST Delivery Point, retries every non-success response (including no answer
within the default 30 s), and keeps a dead message queue. There the lessons of Parts C and E
(idempotency, versions, replay) still apply, but the queue and the retries are Solace's.

The simulator plays Parsable, SAP (via Solace), Blob, Storage Queue, Table Storage and the
Functions queue-trigger runtime on a simulated clock: an hour runs in a second. Your code lives in
`flowlab/starter/tm_flow/`. Standard-library Python, no Azure.

```powershell
cd training\day3\flowlab
python flow.py --help
```

## Part A: how today's design fails (10 min)

```powershell
python flow.py run sap-outage --mode direct
python flow.py run duplicates --mode direct
python flow.py run burst      --mode direct
python flow.py run deploy     --mode direct
```

Write down **lost** and **duplicate** for each. `direct` is today: the HTTP function posts
to SAP while Parsable waits. A 500 goes back to Parsable, and the event is gone: the simulator's Parsable does not retry.
The real one can be asked to (Parsable is a subcontractor, and the webhook contract is one of
the asks in Lab 5). Somebody finds it in New Relic and re-runs it in the ops webapp. Maybe twice.

## Part B: accept → store → enqueue → process (20 min, code)

Implement `accept()` in `starter/tm_flow/intake.py` and a first `process()` in
`starter/tm_flow/processor.py` (the docstrings say what to do; `flowlab_api.py` lists the
ports). Then:

```powershell
python flow.py run calm       --mode queue
python flow.py run sap-outage --mode queue
```

With a simple `process()` the outage run probably shows **poison** instead of lost. The queue retried
instantly, five times in five seconds, and gave up. That's the Storage Queue default
(`visibilityTimeout` 0, `maxDequeueCount` 5). Try `--visibility 60`. Better, but a 20-minute SAP
outage still outlasts 5 × 60 s.

## Part C: make it safe (20 min, code)

1. **Backoff you control.** On `SapUnavailable`, raise `RetryLater(seconds, body)` with an
   attempt counter in the body: 30 s, 1, 2, 4, 8, 15 min. Run `sap-outage` again: 0 lost,
   0 poison. Look at `p95_delay_s`. The queue doesn't make SAP faster: it turns *lost* into *late*.
2. **Idempotency.** `python flow.py run duplicates --mode queue`. Parsable sent ~20 events
   twice. Use `ctx.ledger` with the business key (`parsable:<taskId>:<revision>`): skip what is
   already posted, record after SAP succeeds. Target: duplicate 0.
3. **Bad payloads.** `python flow.py run bad-payload --mode queue`. A payload without a plant
   can never succeed. Reject it in `accept()` with 400 so Parsable shows it at once, instead of
   five retries and a poison message nobody understands.

Discuss: between "SAP said OK" and "ledger updated" your process can crash. What happens then,
and which side (SAP external reference) is the last line of defence?

## Part D: protect SAP from your own scale-out (10 min)

```powershell
python flow.py run burst --mode queue                     # Functions scale out: look at sap_peak and sap_rejected
python flow.py run burst --mode queue --max-instances 1   # functionAppScaleLimit
python flow.py run burst --mode queue --max-instances 1 --batch 8
```

SAP accepts 20 calls/s in this scenario. With the defaults (scale to 20 instances × batch 16)
the backlog drains fast but SAP rejects most calls: a retry storm. With a limit, SAP sees a
steady rate and the queue absorbs the peak. In Azure: `host.json` `extensions.queues.batchSize`
and `functionAppScaleLimit`.

## Part E: the ops console replays (5 min)

```powershell
python flow.py run sap-outage --mode queue --code naive                    # no backoff: poison
python flow.py run sap-outage --mode queue --code naive --replay-at 5000    # ops console replays
```

The poison queue is the DLQ. Re-enqueueing after the cause is fixed is the
whole "re-run" feature, and the ledger makes a replay of something already posted a no-op. In
their webapp this replaces "find it in New Relic, rebuild the request, call the Function".

## Stretch: ready to ship → carrier booked (order matters)

```powershell
python flow.py run shipments --code starter
```

The naive `starter/tm_flow/shipment.py` shows wrong carriers (a revised booking overtaken by
the old one) and missing shipments (a Parsable webhook that never fired). Fix it with
the rules from `v3-architecture-options.md` §6:

1. A carrier event for a shipment we haven't sent to SAP yet: **park it** (`RetryLater`), don't fail it.
2. Apply a carrier event only if its `revision` is newer than what you have. That handles both stale events and duplicates.
3. `reconcile(ctx, ready_in_parsable)` runs every 15 simulated minutes. Start a shipment for every ready item that has none.

Target: `carrier_correct` = 60, `carrier_wrong` 0, `carrier_missing` 0. This is the logic a
Durable orchestration per shipment gives you. On a real Function App it would be the sketch in §6.

## Debrief

| Scenario | direct: lost / dup | queue (yours): lost / dup / poison | p95 delay |
|---|---|---|---|
| sap-outage | | | |
| duplicates | | | |
| burst | | | |
| deploy | | | |

The `deploy` row is the honest one: the queue can't help if the intake itself is down when
Parsable calls. The fixes are slot swaps (Day 2), Parsable retries (`--parsable-retries 3`),
and reconciliation.

**On Azure**, the same `tm_flow` code runs behind a thin adapter:
[`flowlab/azure_adapter/function_app.py`](flowlab/azure_adapter/function_app.py) (reference,
not run in the lab).

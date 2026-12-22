# Lab 7: One SLI, one burn-rate alert (35 min, in pairs)

**Goal:** define reliability the way the business sees it: *per integration flow*, not
"is the Function App up?". Then alert on how fast the error budget burns, not on every error.

## Part A: write the SLO (10 min)

Template, for the flow **Parsable task completed → SAP status**:

> **99.5%** of Parsable task completions are **posted to SAP within 5 minutes**, measured
> over **28 days**. Events rejected at the door (400, caller told) don't count.

Write one more for a flow they care about (e.g. ready to ship → carrier visible in Parsable
within 1 business day). Who would notice if it were missed, and how soon?

## Part B: compute it on simulated data (10 min)

Lab 8's simulator writes one line per event. Compare today's design with the queue:

```powershell
cd training\day3\flowlab
python flow.py run sap-outage --mode direct --code solution --out direct.jsonl
python flow.py run sap-outage --mode queue  --code solution --out queue.jsonl
python flow.py slo direct.jsonl
python flow.py slo queue.jsonl
python flow.py slo queue.jsonl --within 3600
```

Discuss:
- Neither design meets "within 5 minutes" during a 20-minute SAP outage. The queue design
  loses nothing, but the SLI counts late events as bad. Is the SLO wrong, or is it telling the
  truth? Would they rather know?
- 99.5% over 28 days allows about 0.5% bad events. At ~409k executions a month, how many is
  that? How much of it did one outage use?

## Part C: the NRQL (15 min)

**SLI** from spans, once Lab 6 is in (names follow the Lab 6 demo; adjust to theirs):

```sql
FROM Span
SELECT percentage(count(*), WHERE error IS NULL AND duration.ms < 300000)
WHERE service.name = 'tm-function-app' AND name = 'process parsable-task-events'
SINCE 28 days ago
```

A truer SLI uses the business timestamps: a custom event `TmFlowEvent` per business event with
`received_at` and `posted_at`, emitted by the processor. Ask: what is the delay from Parsable
to SAP, not how long our span ran?

**Burn-rate alert** (multi-window, the common default for a 99.5% objective):

| Alert | Long window | Short window | Burn rate | Means |
|---|---|---|---|---|
| Page | 1 h | 5 min | 14.4 | 2% of the 28-day budget gone in an hour |
| Ticket | 6 h | 30 min | 6 | 5% gone in six hours |

Bad-event rate that triggers the page: 14.4 × 0.5% = **7.2%** of events in the last hour
(and the last 5 minutes, so it stops when the problem stops). In New Relic: an alert condition
on the NRQL above, or the built-in **Service Levels** feature, which does the burn-rate math
for you. Verify what their New Relic plan includes.

**Plus two alerts that need no SLO math:**
- poison/DLQ depth > 0 for 5 minutes (someone must look at it), and
- oldest message in the queue older than N minutes (the processor is stuck).

## Debrief

Which of today's New Relic alerts would you delete once these exist?

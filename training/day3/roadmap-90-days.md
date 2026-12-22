# 90-day roadmap (filled in at the Day 3 closing, with the PO and functional leads)

One row per decision from the three days. The roadmap is an evolution path: start from the
target state you would pick if nothing constrained you (see `training/reference/external-examples.md`
for how other companies got there), then list the steps toward it. Every row has an owner. Step 1 is
something the team can start alone in week 1–2; the steps that need AEP, the Solace owners or
Parsable follow it, each with a name and a date.

| ADR / topic | Target state | Owner | Step 1, the team alone (week 1–2) | Next steps with AEP / Solace owners / Parsable (who, by when) | Done when (measurable) |
|---|---|---|---|---|---|
| ADR-001 branching | | | e.g. freeze `taskmanagement/development` for new work | AEP: create the TM repo with admin rights for TM; authorize TM's pipeline on service connections | one SHA per change, 0 cherry-picks for 4 weeks |
| ADR-002 pipeline & release | | | e.g. own TM repo + pipeline with pytest and ruff; team leader sets up Environments + approvals | | Prod deploys from one artifact; `/_meta/version` everywhere |
| ADR-003 environments | | | e.g. stop the Dev timers (175k exec/month) | | Dev cost/noise down N% |
| ADR-004 compute & patterns | | | e.g. Blueprints per domain in the same app | Storage Queues on the existing account (RFC) | queue intake live for 1 flow |
| Observability (Lab 6/7) | | | OTel `new_relic_tracer` drop-in on the Parsable → SAP path | OTLP ingest key | one trace per event; SLO + burn-rate alert live |
| Reliability (Lab 8) | | | ledger + idempotency key in the processor | | 0 manual re-runs from New Relic in a month |
| Ready-to-ship flow | | | reconciliation timer (read-only report first) | | 0 gaps found for 4 weeks |

## Success metrics (baseline from Lab 0, measured again at day 90)

| Metric | Day 1 baseline | Target day 90 |
|---|---|---|
| Lead time for a change (commit → Prod) | | |
| Deployment frequency (Prod) | | |
| Change failure rate | | |
| Time to restore | | |
| Manual re-runs from the ops webapp per month | | |
| Events lost (reconciliation gaps) per month | | |

## Check-ins

- Day 30: <!-- date, who --> · Day 60: <!-- --> · Day 90: <!-- --> (compare with the baseline above)

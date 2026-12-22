# 90-day roadmap (filled in at the Day 3 closing, with the PO and functional leads)

One row per decision from the three days. Every row has an owner and a first step that needs
**no approval**, so something moves on Monday even if AEP takes weeks.

| ADR / topic | Decision | Owner | First step, no approval needed (week 1–2) | AEP ask (who, by when) | Done when (measurable) |
|---|---|---|---|---|---|
| ADR-001 branching | | | e.g. freeze `taskmanagement/development` for new work | branch policies on `main` for `taskmanagement/**` | one SHA per change, 0 cherry-picks for 4 weeks |
| ADR-002 pipeline & release | | | e.g. pytest + ruff in the current pipeline | service connections, Environments, tag permission | Prod deploys from one artifact; `/_meta/version` everywhere |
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

# Day 2: Ship safely (pipeline, gates, releases, subscription)

**Goal of the day:** a pipeline that builds the TM artifact once and promotes it, a release
process that doesn't need branches, and an RFC that gets TM a queue.

| Time | Session | Material |
|---|---|---|
| 09:00–09:15 | Recap, ADR-001 open questions | Day 1 ADR |
| 09:15–10:00 | Pipeline architecture for a team that owns its repo and pipeline, deploying through AEP's subscriptions | `pipelines/templates/deploy-function.yml` as the walkthrough |
| 10:00–12:00 | **Lab 3**: build once, promote many | [`lab3-pipeline.md`](lab3-pipeline.md), `pipelines/`, `tools/pipeline_local.py` |
| 12:00–13:00 | Lunch | |
| 13:00–13:45 | Testing pyramid for integrations without a live Dev | `v3-training.md` Day 2; golden repo contract tests as the example |
| 13:45–14:45 | Release ≠ deploy + **Lab 4** | [`lab4-release.md`](lab4-release.md) |
| 14:45–15:00 | Break | |
| 15:00–15:45 | Working without owning the subscription (with AEP if possible) | discussion |
| 15:45–16:45 | **Lab 5**: the RFC that unlocks a queue | [`lab5-rfc.md`](lab5-rfc.md), [`rfc-template.md`](rfc-template.md), `infra/` |
| 16:45–17:00 | Decision round 2: ADR-002 and ADR-003 | [`adr-002-003-pipeline-and-environments.md`](adr-002-003-pipeline-and-environments.md) |

Slides: [`slides/`](slides/) (20 slides, speaker notes on each; rendered with the other decks on Pages).

## Setup

Same as Day 1: Git ≥ 2.40 and Python 3.12 (or `uv`). No Azure, no network. The YAML and Bicep
are written and reviewed in the labs. Running them for real needs an Azure DevOps project and a
subscription, which is the stretch goal / trainer demo.

## Tools

| Tool / file | What it does | Used in |
|---|---|---|
| `tools/pipeline_local.py` | Runs the pipeline stages locally on the Day 1 trunk sandbox: validate, build once, deploy to folder-environments, smoke test, Tosca gate (stub), approvals, auto-rollback, app-setting changes, release notes | Labs 3, 4 |
| `pipelines/azure-pipelines.starter.yml` | Starter with six TODOs | Lab 3 |
| `pipelines/azure-pipelines.yml` | Reference solution | Lab 3 |
| `pipelines/templates/deploy-function.yml` | Deploy one artifact to one environment (slot, smoke test, swap, swap back, Tosca, New Relic marker, env tag) | Lab 3 |
| `infra/storage-queues.bicep`, `infra/service-bus.bicep` | The two queue options as IaC, managed identity only | Lab 5 |

## Trainer checklist

- [ ] `uv run pytest training/day2/tests -q` passes on the delivery laptop.
- [ ] Pre-work received: their current pipeline YAML, who approves Acc/Prod today, how Tosca
      is triggered, plan SKUs (slots?), Bicep or Terraform at AEP.
- [ ] Replace the `<angle bracket>` placeholders in the solution with their real values if
      they shared them. Otherwise they become the Lab 3 Part D list.
- [ ] AEP contact confirmed for 15:00 (subscription session) and ideally for the Lab 5 review.
- [ ] Optional: an Azure DevOps project + sandbox Function App (Premium, with a slot) to run
      the real YAML as a demo. Every input marked "verify" in the template checked once against it.
- [ ] Failure numbers for the Lab 5 RFC: failed invocations (New Relic) and manual re-runs
      (their ops webapp) for the last 30 days.

## What participants leave with

1. A working `azure-pipelines.yml` + deploy template for TM's own repo, and the list of what AEP must provide.
2. A per-plant flag module and a release-notes step. The release calendar becomes an enablement calendar.
3. An RFC + Bicep for the queue, peer-reviewed, ready to send.
4. ADR-002 (pipeline and release) and ADR-003 (environments) drafts.

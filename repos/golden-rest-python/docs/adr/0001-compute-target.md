# ADR 0001 — Compute target: Azure Functions

- **Status**: Accepted
- **Date**: 2026-10-01
- **Decides**: [`docs/00-decisions.md`](../../../../docs/00-decisions.md) D2
- **Supersedes**: the plan's recommendation of Azure Container Apps

## Context

The plan recommended Azure Container Apps for the REST and GraphQL services, on the
grounds that one container image runs locally, in CI and in Azure, and that a
long-lived process suits GraphQL.

The decision taken was **Azure Functions**.

## Decision

Azure Functions, Python v2 programming model, with the FastAPI application mounted
through `AsgiFunctionApp` in [`function_app.py`](../../function_app.py).

The application is unaffected. `create_app()` returns a standard ASGI app; the
Functions host is one of three things that can serve it, alongside uvicorn locally
and `httpx.ASGITransport` in the tests. That is the property worth protecting, and
it is why this ADR is short: the compute target is a deployment concern, and the
repo is arranged so that it stays one.

## Consequences

### What we gain

- Consumption billing with real scale-to-zero, which matters for a training
  environment of one resource group per participant (D6) that sits idle most of the week.
- One deployment model across all three golden repos. The ETL repo already needs
  Functions for blob-triggered ingest; with this decision there is one thing to learn,
  one Terraform module shape, one CI deployment job.
- No cluster, no ingress controller, no node pool. The team is not going to operate
  Kubernetes, and Container Apps is close enough to it to require the vocabulary.

### What it costs, and what we do about it

- **Cold starts.** A consumption-plan Python worker takes a second or two to come
  back. Production uses an Elastic Premium plan with one always-ready instance;
  the training environment does not, and participants should see a cold start so
  the trade-off is concrete rather than theoretical.
- **The 230-second platform timeout.** `host.json` sets `functionTimeout` to
  3m50s, deliberately under it. This is the real reason `POST /v1/orders/{id}/exports`
  is asynchronous: a synchronous export is a request that works until the day a
  customer has a large enough order, and then fails in a way the client cannot
  distinguish from a network fault.
- **The host owns HTTP.** uvicorn worker counts, keep-alive and HTTP/2 settings do
  not apply. Anything that needs them does not belong in this repo.
- **Streaming responses are awkward.** Nothing here streams. If something needs to,
  revisit this ADR rather than fighting the host.

### What would change our mind

GraphQL (repo 2) wants a long-lived process for DataLoader batching and a warm
persisted-query cache. If profiling shows the Functions model costing more than it
saves there, split the decision per repo rather than reopening it everywhere —
the plan's note that "Functions remain a legitimate choice for event-triggered
glue" cuts both ways, and a split is cheaper than a migration.

## Alternatives

**Azure Container Apps** (the recommendation). Better fit for GraphQL, one artifact
across environments, and a more conventional operational model. Rejected on the
grounds above; the cost is mostly borne by repo 2, and is recorded here so that
repo 2's authors inherit the argument rather than rediscovering it.

**App Service.** Neither scale-to-zero nor an event-trigger story. No advantage over
either alternative for this workload.

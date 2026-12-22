# ADR-004: Compute platform and integration patterns for Task Management

- **Status:** Draft (decision workshop, Day 3)
- **Date:** <!-- fill in -->
- **Deciders:** TM developers, PO Task Management
- **Consulted:** AEP platform team

## Context

- ~70 Python functions in one Function App per environment, mostly HTTP-triggered from Parsable
  and Solace. ~409k executions/month in Prod (about 10 a minute).
- Lab 8: with a queue in front, the same Functions lost 0 events in an SAP outage, a burst and
  duplicate webhooks. The problems were design, not platform.
- Load: <!-- peak per minute at shift change, from pre-work -->
- Approval cost of a new Azure service: <!-- weeks, from their experience -->

## Step 1: pattern per flow (not one answer for the whole app)

| Flow | Kind | Pattern | New service? |
|---|---|---|---|
| | someone waits for the answer | plain HTTP function | no |
| | one-way event | HTTP intake → queue → processor | Storage Queue: no |
| Ready to ship → carrier | multi-step, waits, order matters | Durable Functions per shipment | no |
| Reconciliation Parsable ↔ SAP | scheduled safety net | timer function | no |
| | | | |

## Step 2: score the platform options (1 = poor, 5 = great)

Weights: agree them **before** scoring.

| Criterion | Weight | (a) Functions as-is | (b) Functions by domain + queue + selective Durable | (c) Container Apps | (d) Logic Apps Standard + Service Bus |
|---|---|---|---|---|---|
| Approval cost at AEP | | | | | |
| Team skills today | | | | | |
| Built-in retry / DLQ / replay | | | | | |
| "What runs where" visibility | | | | | |
| Local development | | | | | |
| Long-running SAP calls, waiting days | | | | | |
| Deploy one domain without the others | | | | | |
| Cost at ~409k executions/month | | | | | |
| Migration effort from today | | | | | |
| **Weighted total** | | | | | |

## Decision

- [ ] (b) now: Functions split by domain, queue-fronted intake, Durable for <!-- flows -->
- [ ] API Management in front, if AEP runs it (Parsable URLs stop depending on how we split apps)
- [ ] (c) Container Apps as the documented exit, made cheap by keeping `tm_flow`-style code
      framework-agnostic (Lab 8 adapter, golden repo ADR 0001)
- [ ] Other: ___

## What would change our mind

<!-- e.g. sustained load above N/min, calls longer than the Functions timeout, AEP forbids
Storage Queues, a Functions plan change that removes slots -->

## Consequences

**First step that needs no approval:** <!-- e.g. Blueprints per domain inside the same app -->

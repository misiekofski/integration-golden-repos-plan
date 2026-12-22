# ADR-004: Compute platform and integration patterns for Task Management

- **Status:** Draft (decision workshop, Day 3)
- **Date:** <!-- fill in -->
- **Deciders:** TM developers, PO Task Management
- **Consulted:** AEP (Analytics Enablement Platform)

## Context

- ~70 Python functions in one Function App per environment, mostly HTTP-triggered from Parsable
  and Solace. ~409k executions/month in Prod (about 10 a minute).
- Lab 8: with a queue in front, the same Functions lost 0 events in an SAP outage, a burst and
  duplicate webhooks. The problems were design, not platform.
- Load: <!-- peak per minute at shift change, from pre-work -->
- Solace already sits in front of the SAP → Parsable direction: it pushes to the Functions over a
  REST Delivery Point, redelivers on every non-success response (default wait 30 s,
  max-redelivery unlimited by default) and has a dead message queue. Ordering is not kept with
  more than one RDP connection (default 3).
  [Solace REST consumers](https://docs.solace.com/API/REST/REST-Consumers.htm),
  [RDP settings](https://docs.solace.com/Cloud/Broker-Manager/config-rdps-cloud.htm)
- The Parsable → SAP direction has nothing in front of the Functions (webhook straight in).
- Function App plan: any plan can host TM, and the plan can change (Flex → Dedicated/Premium, or
  Dedicated → Flex). Choosing it is part of this ADR:
  - Premium/Dedicated: deployment slots (the Day 2 swap-and-rollback), always-on instances, VNet
    integration; you pay for reserved instances.
  - Flex Consumption: per-function scaling and pay-per-use, but no slots, so a deploy is "deploy →
    smoke test → redeploy the previous artifact on failure" (`useSlot: false` in the Day 2
    template). Rolling updates are in preview **⚠ verify**.
    [Flex Consumption](https://learn.microsoft.com/en-us/azure/azure-functions/flex-consumption-plan)
  - Linux Consumption gets no Python newer than 3.12 and retires on 2028-09-30 **⚠ verify**.
    [Consumption plan](https://learn.microsoft.com/en-us/azure/azure-functions/consumption-plan)
  - Any plan: an HTTP-triggered function has 230 s to answer; a Python worker runs one
    invocation at a time per instance unless the code is `async` or
    `FUNCTIONS_WORKER_PROCESS_COUNT` is raised.
    [Scale and hosting](https://learn.microsoft.com/en-us/azure/azure-functions/functions-scale),
    [Python performance](https://learn.microsoft.com/en-us/azure/azure-functions/python-scale-performance-reference)
  - The Python v2 programming model's *blueprints* split ~70 functions into modules per domain
    inside one app, which is a cheap first step toward option (b).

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

<!-- e.g. sustained load above N/min, calls longer than the Functions timeout, a need for
ordering per key that Storage Queues can't give, a plan change that removes slots -->

## Consequences

**First step:** <!-- e.g. Blueprints per domain inside the same app -->

# Lab 5: Write the RFC that unlocks a queue (60 min, in pairs, then peer review)

**Goal:** a one-page request AEP can say yes to, plus the infrastructure PR that goes with it.
Today TM has no queue between Parsable/SAP and the Functions, so a failed call is a lost
event and someone re-runs it by hand from the ops webapp. The fix needs a queue, and a queue
needs approval. This lab is about getting that approval.

**Why a lab about writing:** the approval process is one of their top pain points, and it
isn't going away. An RFC with evidence, a cost, a security story and a rollback is what turns
months into weeks.

## Part A: decide the pattern per flow (15 min)

Not every flow needs the same thing. Only some need a queue, and very few need an orchestration. Fill this in for
**their** flows (the inventory from the pre-work):

| Kind of flow | Example at TM | Pattern | Needs |
|---|---|---|---|
| Someone waits for the answer (applet lookup) | Parsable asks SAP for material data | Plain HTTP function, short in-process retry, timeout | nothing new |
| One-way event, order doesn't matter | Parsable task completed → SAP status | HTTP intake → Blob + **queue** → processor | **a queue** |
| Multi-step, waits for the other side, order matters | Ready to ship → SAP delivery → carrier booked → Parsable | **Durable Functions**, one instance per shipment (`v3-architecture-options.md` §6) | nothing new (existing Storage) |
| Scheduled / safety net | Reconciliation Parsable ↔ SAP, master data sync | Timer function | nothing new |
| *(your flow)* | | | |

The mix is the point: Functions stay the platform. Most flows get a queue in front, a few
get Durable, and nothing gets rewritten.

## Part B: write the RFC (30 min)

Copy [`rfc-template.md`](rfc-template.md) and fill it in. The options to compare:

| Option | Approval cost | DLQ / retries | Ordering | Notes |
|---|---|---|---|---|
| **1. Storage Queues** in the existing Storage account | Lowest: no new service | Poison queue after `maxDequeueCount` | No | 64 KB per message: payload in Blob. [`infra/storage-queues.bicep`](infra/storage-queues.bicep) |
| **2. TM-owned queues on Solace** | Solace team, not Azure | Dead-message queue, max redelivery | Per queue / partition | SAP side is already on Solace. Who owns ops? |
| **3. Azure Service Bus** | New service: full RFC | DLQ with reason, scheduled retry, duplicate detection | Sessions (FIFO per key) | [`infra/service-bus.bicep`](infra/service-bus.bicep) |

Rules for a good RFC:
- **Evidence, not opinion.** How many events failed last month? How many manual re-runs from
  the ops webapp? (New Relic: failed invocations per function; their webapp's re-run log.)
- **Small first step.** Ask for option 1 now, option 3 later *if* the numbers justify it.
- **Security answers before they're asked:** managed identity, no keys (`disableLocalAuth`),
  least-privilege role on one resource, private endpoint if policy requires it.
- **Who runs it:** alert on poison/DLQ depth > 0, a runbook, the ops webapp re-enqueues.
- **How to undo it:** the intake can be switched back to direct processing by a flag.

## Part C: the infrastructure PR (10 min)

Read the Bicep for your option and answer the review questions in the files:
- `storage-queues.bicep`: why are the poison queues created up front? Is the role scope right?
- `service-bus.bicep`: why `disableLocalAuth`? Why sessions on `tm-shipments` only? What should `lockDuration` be based on?

If the Azure CLI is installed: `az bicep build --file training/day2/infra/storage-queues.bicep`.

## Part D: peer review (15 min)

Swap RFCs with another pair. Review as AEP would, and answer each with yes / no / unclear:

1. Can I tell in 30 seconds what is being asked for, and why now?
2. Is there a number that shows the problem is real?
3. Is the cheapest option that solves it the one requested?
4. Do I know the monthly cost, who gets paged, and how it is undone?
5. Does anything need a secret, a public endpoint or a broad role? Is that justified?

Then fix the RFC. It goes to AEP after the training, with the Bicep as the PR.

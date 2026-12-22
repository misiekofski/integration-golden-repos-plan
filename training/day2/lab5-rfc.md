# Lab 5: Write the RFC for a reliable intake (60 min, in pairs, then peer review)

**Goal:** a one-page proposal for the target design of the intake, plus the infrastructure PR
that goes with it.
Look at the two directions separately, because they are not in the same state:

- **Parsable → Functions → SAP.** Parsable calls a webhook and nothing sits in front of the
  Functions. A failed call is a lost event, and someone re-runs it by hand from the ops webapp.
  **This is the leg that needs TM's own queue.** This lab designs it and writes the request
  that adds it.
- **SAP → Solace → Functions → Parsable.** Solace already pushes messages to the Functions over
  a REST Delivery Point (RDP). The RDP redelivers on every non-success response, including a
  timeout (default response wait 30 s, max-redelivery unlimited by default), and the broker has
  a dead message queue (DMQ). This leg does not need a new queue. It needs idempotent functions
  that answer within the wait time, and the right Solace settings, which belong to the Solace
  owners (see the asks below). Sources: [Solace REST consumers](https://docs.solace.com/API/REST/REST-Consumers.htm),
  [RDP settings](https://docs.solace.com/Cloud/Broker-Manager/config-rdps-cloud.htm),
  [DMQ](https://docs.solace.com/Messaging/Guaranteed-Msg/Setting-Dead-Msg-Queues.htm).

**Why a lab about writing:** teams that integrate well make architecture changes in writing:
a short proposal with evidence, a cost, a security story and a rollback, reviewed by the
people who run the platform. The same document is the decision record afterwards.

## Part A: decide the pattern per flow (15 min)

Not every flow needs the same thing. Only some need a queue, and very few need an orchestration. Fill this in for
**their** flows (the inventory from the pre-work):

| Kind of flow | Example at TM | Pattern | Needs |
|---|---|---|---|
| Someone waits for the answer (applet lookup) | Parsable asks SAP for material data | Plain HTTP function, short in-process retry, timeout | nothing new |
| One-way event, order doesn't matter | Parsable task completed → SAP status | HTTP intake → Blob + **queue** → processor | **a queue** |
| Event from SAP, pushed by Solace (RDP) | SAP delivery created → Parsable | Idempotent HTTP function, answers in < 30 s, checks a version before writing to Parsable. Solace redelivers; failures end in the Solace DMQ | nothing new; settings from the Solace owners |
| Multi-step, waits for the other side, order matters | Ready to ship → SAP delivery → carrier booked → Parsable | **Durable Functions**, one instance per shipment (`v3-architecture-options.md` §6) | nothing new (existing Storage) |
| Scheduled / safety net | Reconciliation Parsable ↔ SAP, master data sync | Timer function | nothing new |
| *(your flow)* | | | |

The mix is the point: Functions stay the platform. Most flows get a queue in front, a few
get Durable, and nothing gets rewritten.

## Part B: write the RFC (30 min)

Copy [`rfc-template.md`](rfc-template.md) and fill it in. The options to compare:

| Option | What it adds | DLQ / retries | Ordering | Notes |
|---|---|---|---|---|
| **1. Storage Queues** in the existing Storage account | Nothing new: the existing account | Poison queue after `maxDequeueCount` | No | 64 KB per message: payload in Blob. [`infra/storage-queues/`](infra/storage-queues/main.tf) |
| **2. TM-owned queues on Solace** | Queues on the existing broker (Solace team) | Dead message queue, max redelivery | Per queue / partition (an RDP with several connections does not keep order) | The broker already exists. The intake would publish to Solace, and an RDP pushes back to the processor. Who owns ops? |
| **3. Azure Service Bus** | A new Azure service | DLQ with reason, scheduled retry, duplicate detection | Sessions (FIFO per key) | [`infra/service-bus/`](infra/service-bus/main.tf) |

Rules for a good RFC:
- **Evidence, not opinion.** How many events failed last month? How many manual re-runs from
  the ops webapp? (New Relic: failed invocations per function; their webapp's re-run log.)
- **Step by step.** Start with the option that solves today's problem (often option 1) and
  write down what would move you to the next one (e.g. ordering per key → Service Bus sessions).
- **Security answers before they're asked:** managed identity, no keys (`local_auth_enabled = false`),
  least-privilege role on one resource, private endpoint if policy requires it.
- **Who runs it:** alert on poison/DLQ depth > 0, a runbook, the ops webapp re-enqueues.
- **How to undo it:** the intake can be switched back to direct processing by a flag.

## Part C: the infrastructure PR (10 min)

Read the Terraform for your option (`main.tf` in each folder) and answer the review questions:
- `infra/storage-queues/`: why are the poison queues created up front? Is the role scope right?
- `infra/service-bus/`: why `local_auth_enabled = false`? Why sessions on `tm-shipments` only? What should `lock_duration` be based on?

If Terraform is installed, check it without an Azure login:

```powershell
cd training\day2\infra\storage-queues
terraform init -backend=false
terraform validate
```

## Part D: peer review (15 min)

Swap RFCs with another pair. Review as AEP would, and answer each with yes / no / unclear:

1. Can I tell in 30 seconds what is being asked for, and why now?
2. Is there a number that shows the problem is real?
3. Is the cheapest option that solves it the one requested?
4. Do I know the monthly cost, who gets paged, and how it is undone?
5. Does anything need a secret, a public endpoint or a broad role? Is that justified?

Then fix the RFC. It goes to AEP after the training, with the Terraform as a PR in TM's own repo
(`infra/`).

## Asks that are not an RFC

These go out after the training too, but they are questions to the owners of what TM already
uses, not requests for new services.

**To the Solace owners** (for the SAP → Parsable leg):
1. Broker version. Before 10.25.10, only messages the publisher marks DMQ-eligible reach the DMQ.
2. Max-redelivery on the queues behind TM's RDPs. Unlimited (the default) means a bad message is
   retried forever every few seconds.
3. Who monitors the DMQ, and how TM sees what landed there.
4. Response wait time (default 30 s) and outgoing connection count (default 3) of TM's RDPs.
   The connection count caps how many calls hit TM at once, and with more than one connection
   the order is not kept.
5. Can HTTP status codes be configured as "Rejected" (broker 10.12+), so a permanently bad
   payload goes straight to the DMQ instead of being retried?

**To Parsable** (a subcontractor of the client: what the business requires gets implemented):
1. A webhook contract: retry policy on non-2xx and timeouts, request signing, an idempotency key
   per event, and a version or revision field so TM can tell older from newer.
2. API rate limits for writing back, and a persistent system-user token for TM (login tokens
   expire after 30 days), stored in Key Vault with a rotation runbook.
   Source: [Parsable API docs](https://apidocs.parsable.com/).

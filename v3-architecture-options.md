# Heineken Task Management — Architecture & Operations Deep Dive (v3 companion)

Trainer's reference behind Day 2 and Day 3 of [`v3-training.md`](v3-training.md). It answers
five questions left open after the kick-off meeting:

1. [Is Azure Functions the right compute? What are the alternatives?](#1-is-azure-functions-the-right-compute)
2. [How can devs see *what code is deployed where* and debug each environment?](#2-what-code-is-deployed-where-and-how-to-debug-it)
3. [Their home-built webapp that reads New Relic and re-runs failed Functions](#3-their-ops-webapp-keep-it-change-its-backend)
4. [New Relic as the single place for logs](#4-new-relic-as-the-log-store)
5. [Retries, DLQ and replay: the options](#5-retries-dlq-and-replay)

> Items marked **⚠ verify** depend on Azure/New Relic product details or Heineken's SKUs and
> policies. Check them against current docs and the pre-work answers before presenting.

---

## 0. The workload, in numbers

Choose the architecture for the workload they actually have, not a generic one:

- **Ingress:** Parsable applets/webhooks (HTTP POST with JSON) and Solace (SAP side) call ~70
  HTTP endpoints.
- **Volume:** ~409k executions/month in Prod, about **10/min on average**. It is probably
  bursty around shift changes, but small either way.
- **Work per call:** validate, map, call SAP (via Solace) / Parsable API / Databricks, write to
  Blob. It is I/O-bound glue, and most calls are short-lived.
- **Team:** 7 Python devs who also do support. There is no dedicated ops team.
- **Platform:** AEP (Analytics Enablement Platform) runs the subscriptions and the Azure DevOps
  organization. A new Azure service goes in as a short written proposal (RFC) with the IaC as a PR.

What this means: the **compute choice is not the bottleneck**. The pain comes from the *shape*
around it: one deployment unit, synchronous processing with no durable buffer, no versioning,
and observability used as a log bucket. Any compute option inherits these problems unless the
shape is fixed.

### 0.1 What the existing estate already gives you

The training changes only what runs inside Azure. Parsable, Solace and SAP are given, so start
from what they already do. Public sources, checked 2026-12-22. The values below are Solace's and
Microsoft's defaults, not Heineken's configuration; the real settings are asks to the Solace owners.

**Solace → Functions (SAP → Parsable direction): REST Delivery Point (RDP), confirmed.**
- The broker counts 200, 201, 204 and 205 as success. Every other response, and no response
  within the *max response wait time* (default **30 s**, range 1–300 s), is retried.
  *Max-redelivery* on the queue defaults to **unlimited**; when it runs out, the message goes to
  the dead message queue (DMQ, default `#DEAD_MSG_QUEUE`).
  [REST consumers](https://docs.solace.com/API/REST/REST-Consumers.htm),
  [status codes](https://docs.solace.com/API/RESTMessagingPrtl/Solace-REST-Status-Codes.htm),
  [RDP settings](https://docs.solace.com/Cloud/Broker-Manager/config-rdps-cloud.htm)
- Before broker 10.25.10 only messages the publisher marks DMQ-eligible reach the DMQ. From
  10.12 a list of HTTP status codes can be configured as "Rejected": no retry, straight to the
  DMQ. [DMQ](https://docs.solace.com/Messaging/Guaranteed-Msg/Setting-Dead-Msg-Queues.htm)
- *Outgoing connection count* defaults to **3**, one message per connection at a time. It caps
  concurrency into the Functions, and with more than one connection **ordering is not kept**.
- Consequences for TM: every function behind an RDP must be **idempotent**, must answer within
  the wait time (or the Solace owners raise it), and must check a version/revision before
  writing to Parsable. This leg does **not** need a TM queue: Solace is the queue. TM's runbook
  ends at "the message is on the Solace queue or in the DMQ". The SAP → Solace hop belongs to
  another team, and Solace is SaaS with vendor support: TM assumes it works and escalates to that
  team or Solace support when it doesn't.
- Asks to the Solace owners: broker version, max-redelivery on TM's queues, who watches the DMQ,
  rejected status codes, wait time and connection count per RDP (Lab 5).

**Parsable → Functions (Parsable → SAP direction): webhook, nothing in front.**
- Parsable is now part of CAI Software (acquired 2024).
  [CAI announcement](https://www.newswire.com/news/cai-software-llc-acquires-parsable-inc-a-leading-connected-worker-22429489)
- Public docs say nothing about webhook retries, timeouts, signing or ordering. Parsable is the
  client's subcontractor and implements these when the business requires them, so they are an
  **ask**: a webhook contract with retry policy, signing, an idempotency key and a revision field.
- Writing back uses an HTTP RPC API derived from Thrift (`POST /api/<module>` with
  `{method, arguments}`, header `Authorization: Token <JWT>`). Login tokens expire after 30 days;
  a persistent system-user token is issued by Parsable. Keep it in Key Vault with a rotation
  runbook. Rate limits are not documented: ask. [Parsable API](https://apidocs.parsable.com/)
- This is the leg where TM's own queue belongs (§5, Lab 5, Lab 8).

**Azure Functions (Python), whatever the plan.**
- An HTTP-triggered function has 230 s to answer. A Python worker runs one invocation at a time
  per instance unless the code is `async` or `FUNCTIONS_WORKER_PROCESS_COUNT` is raised.
  [Scale and hosting](https://learn.microsoft.com/en-us/azure/azure-functions/functions-scale),
  [Python performance](https://learn.microsoft.com/en-us/azure/azure-functions/python-scale-performance-reference)
- Plan: any of them can host TM, and the plan can change (Flex → Dedicated/Premium, or
  Dedicated → Flex). It is a trade-off the team decides: Premium/Dedicated give deployment slots,
  always-on instances and VNet integration; Flex Consumption gives per-function scaling and
  pay-per-use, but has **no slots** (rolling updates are in preview **⚠ verify**), so a deploy
  there is "deploy → smoke test → redeploy the previous artifact on failure". Linux Consumption
  gets no Python beyond 3.12 and retires 2028-09-30 **⚠ verify**.
  [Flex Consumption](https://learn.microsoft.com/en-us/azure/azure-functions/flex-consumption-plan),
  [Consumption](https://learn.microsoft.com/en-us/azure/azure-functions/consumption-plan)
- The Python v2 model's blueprints split ~70 functions by domain inside one app.
- OpenTelemetry: `"telemetryMode": "OpenTelemetry"` in host.json, OTLP export to New Relic via
  `OTEL_EXPORTER_OTLP_ENDPOINT` / `OTEL_EXPORTER_OTLP_HEADERS` (Day 3 Lab 6). Carrying
  `traceparent` through Solace user properties is not verified.
  [OpenTelemetry in Functions](https://learn.microsoft.com/en-us/azure/azure-functions/opentelemetry-howto)

**Heineken, public context** (for the trainer; not on slides):
- Solace is the eventing layer of Heineken's "Digital Backbone", publish once / many
  subscribers, at least 25M business messages a month (2022).
  [Solace customer story](https://solace.com/company/customers/heineken/),
  [Diginomica](https://diginomica.com/heinekens-event-driven-architecture-key-becoming-connected-brewer)
- A global S/4HANA core on Azure. [IBM case study](https://www.ibm.com/case-studies/heineken)
- Their Azure integration platform uses API Management and Azure Functions, with APIOps through
  Azure DevOps. [Microsoft customer story](https://www.microsoft.com/en/customers/story/26354-heineken-azure-api-management)

---

## 1. Is Azure Functions the right compute?

### 1.1 Options

| Option | What it looks like for TM | Strengths for them | Weaknesses for them | New approvals |
|---|---|---|---|---|
| **A. Functions as-is** (1 app, 70 HTTP functions) | Today | Known, cheap at this volume | Blast radius = everything. Sync processing, no retries/DLQ. 230 s HTTP limit. | None |
| **B. Functions, reshaped** *(recommended now)* | 4–5 apps by domain. Thin HTTP ingress → queue → processor functions. Durable Functions for multi-step SAP flows. | Same language/tooling. Native queue triggers give retries + poison/DLQ. Durable gives retry policies, run history, restart. | Still serverless limits (cold start, timeouts). Several apps to operate. | New Function Apps. Queue (can start on existing Storage account, see §5). |
| **C. Azure Container Apps** (+ KEDA, Jobs) | One container image per domain. KEDA scales on queue length. Jobs for batch work. | **Image digest = exactly what runs** (solves "what's deployed where" by construction). Same image locally, in CI and in Azure. No 230 s limit. Can run FastAPI as-is. | Container registry + ACA environment = 2 approvals. More ops knobs. No built-in run history or replay. | ACR, ACA environment |
| **D. Azure Integration Services**: Logic Apps Standard (+ Service Bus, APIM) | Workflows for orchestration (receive → transform → call SAP → notify). Python stays only for complex mapping (Functions called from Logic Apps). | **Built-in run history with inputs/outputs per step and "Resubmit"**, which is literally what their webapp re-implements. Retry policies per action, declarative. Ops-friendly for non-devs. | Low-code: the team tried Power Automate and moved away. Diffs/code review of workflow JSON are weaker. Python logic splits across two products. Fixed plan cost. | Logic Apps Standard plan, Service Bus, maybe APIM |
| **E. Functions on Container Apps** | Functions programming model, hosted in ACA. | Keeps triggers/bindings, gains image-based deploys. | Niche. Combines the operational surface of both. | ACA |

**Option B is two independent changes. Don't mix up what each one fixes.**

- **Split by domain** fixes *deployment*: smaller blast radius, a deploy of the SAP sync no
  longer restarts the Parsable ingress. It does **nothing** for lost events or retries.
- **Queue between ingress and processing** fixes *reliability*: the HTTP function only stores
  the payload and enqueues (milliseconds, rarely fails); the queue-triggered processor gets
  automatic retries, survives crashes and deploys (the message reappears), and ends in a
  poison queue / DLQ that holds the full message for replay. See §5.

If only one of them can happen first, do the queue.

**Cross-cutting add-on: API Management** in front of whatever compute wins. Parsable applets
are configured with endpoint URLs. If those URLs point at `*.azurewebsites.net`, every
split/migration means re-configuring Parsable. A stable APIM façade (`/tm/v1/...`) makes the
compute behind it replaceable, and adds auth, throttling and request logging. Ask whether AEP
already runs an APIM instance. If it does, this is the cheapest strategic win on the list.

### 1.2 Recommendation to bring to the room

1. **Now: B (reshaped Functions).** It fixes the actual problems: deployment blast radius,
   no buffer, no retries. It needs no new skills.
2. **Use Durable Functions selectively** for flows that are multi-step and must not half-complete
   (e.g. Parsable task → SAP notification → status back to Parsable). It brings retries, state
   and an inspectable history for free, and its state lives in the **existing Storage account**.
3. **Keep a documented exit to C (Container Apps)** for flows that outgrow serverless limits.
   Make it cheap by keeping business logic framework-agnostic (pure Python services + Pydantic
   models; Functions/FastAPI only as a thin adapter). That's the pattern in
   `repos/golden-rest-python` (ADR 0001).
4. **Consider D (Logic Apps) only for orchestration-heavy, mapping-light flows**, and only if
   the business/support side wants to resubmit runs without devs. Don't migrate 70 functions
   to it.

**Mix patterns per flow, don't migrate the platform.** Functions stay the runtime for all
~70 functions; what changes is the pattern each flow uses:

| Kind of flow | Pattern | New Azure service? |
|---|---|---|
| Someone waits for the answer (applet lookup) | Plain HTTP function, short in-process retry, timeout | No |
| One-way event, order doesn't matter (most Parsable/SAP events) | HTTP intake → Blob + queue → queue-triggered processor | Storage Queues: no. Service Bus: yes |
| Multi-step, waits for the other side, order matters (ready to ship → carrier booked, §6) | Durable Functions, one instance per business key | No (existing Storage) |
| Scheduled, batch, safety net (reconciliation, master data) | Timer function; Container Apps Job only if it outgrows Functions limits | No / yes |

Durable is for the few flows that need state and waiting. Putting every flow into an
orchestrator would add determinism rules and versioning work for no gain.
Lab 5 (Day 2) fills this table for their real flows.

**Decision criteria to score in the Day 3 workshop:** approval cost · team skill fit · "what's
deployed" visibility · built-in retry/replay · local dev experience · cost at 400k exec/month ·
long-running calls · migration effort from today.

---

## 2. "What code is deployed where", and how to debug it

### 2.1 Why they have environment branches

Their branching slide says it directly: *"Directly inspect and work with the code for each
environment (e.g., in Visual Studio Code)."* The env branches are a **visibility tool**. If we
remove them without a replacement, they will come back.

### 2.2 Replacement: every artifact knows what it is, every environment says what it runs

| Mechanism | How | What the dev does |
|---|---|---|
| **Version stamp in the artifact** | Pipeline writes `version.json` (`git_sha`, `build_id`, `build_url`, `built_at`, `pr`) into the zip and sets app settings `APP_VERSION`/`GIT_SHA`. | — |
| **Version endpoint** | `GET /api/_meta/version` (function-key or Entra protected) returns `version.json`, plus `/api/_meta/health`. | `curl .../_meta/version` → SHA |
| **Moving env tags** *(the direct replacement for env branches)* | After each successful deploy the pipeline force-moves `env/dev`, `env/test`, `env/acc`, `env/prod` to the deployed SHA, and adds an immutable `release/2027.01.15.1` tag on Prod. | `git checkout env/prod`, the same experience as `git checkout taskmanagement/acceptance`, but nobody merges into it |
| **Azure DevOps Environments** | Each deploy stage targets an Environment. Azure DevOps keeps a per-environment deployment history with commits and linked work items. | Open *Environments → Acceptance* to see what's there, since when, and which tickets |
| **Diff between environments** | `git log env/acc..env/prod --oneline` / `git diff env/test env/acc` | "What will go to Prod if we promote Acc?" becomes a one-liner, and it's the basis for release notes |
| **Telemetry carries the version** | OTel resource attributes `service.version=<sha>`, `deployment.environment=prod`, `service.name=tm-sap-sync`. | Filter errors by version in New Relic. Spot "errors started with build X". |
| **Deployment markers** | Pipeline posts a change-tracking event to New Relic after each deploy **⚠ verify** (NerdGraph change tracking). | Vertical line on charts: "deploy happened here" |

In TM's own repo, the build service needs permission to create/force-push tags under
`refs/tags/env/*`. TM has admin rights on its repo, so TM grants this itself. TM's team leader owns
the Azure DevOps Environments, so read access for all TM devs is also TM's own setting.

### 2.3 Debugging per environment (without needing a debugger in Prod)

The aim is "**reproduce locally with the exact artifact and the exact input**", not attaching
to Azure.

1. **Find the failing request** in New Relic: trace → `trace.id`, `service.version`, and a
   `payload.blob_uri` attribute (see §5 claim-check).
2. **Get the same code:** `git checkout <service.version>`.
3. **Get the same input:** download the archived payload from Blob (devs get *Storage Blob
   Data Reader* on non-prod; read-only on Prod via PIM/just-in-time if policy requires it).
4. **Replay locally:** `func start` + `scripts/replay.py <payload.json> --target local`. The
   handler is a pure Python service, so the same input runs in `pytest` as a regression test.
5. **Live in Azure, when necessary:** Log stream / Live Metrics, Kudu/SCM **⚠ verify** (often
   disabled by AEP policy). Read-only *Reader* + *Monitoring Reader* on all four Function Apps
   for every dev, with *Contributor* only through the pipeline.

This also answers "Dev is dead". Most debugging moves to a local loop with real payloads, which
is faster than any shared environment.

---

## 3. Their ops webapp: keep it, change its backend

They built a webapp that pulls failures from New Relic and **re-runs failed Azure Functions**.
That tells us two things:

- **The need is real and permanent:** support needs an *operations console* (list failures,
  see context, re-run). Respect the work. Don't tell them to throw it away.
- **Its backend is fragile**, because telemetry is being used as a message store:

| Today (inferred, confirm in pre-work) | Risk |
|---|---|
| Payload reconstructed from New Relic logs/span attributes | Attribute/log size limits truncate large payloads **⚠ verify** (~4 KB per attribute in New Relic). Retention ends → no replay. PII ends up in the telemetry store. |
| Re-run = new HTTP call to the Function | Non-idempotent handlers create **duplicates in SAP/Parsable**. No guarantee the re-run uses the same code version. |
| Who re-ran what, when? | Probably no audit trail. Who has the function keys the webapp uses? |
| Failures that never produced telemetry (timeouts, cold-start crashes, host restarts mid-deploy) | Invisible, so they are never re-run. |

**Target:** the webapp stays and its UX stays. Its data source changes:

```
          ┌──────────── New Relic (context: traces, logs, errors) ──┐
          │                                                         │ link by trace.id
Ops webapp ── list failures ─► DLQ / poison queue (source of truth for "what failed")
          ── view payload ──► Blob payload archive (full, original, retained by policy)
          ── re-run ────────► re-enqueue the message (not a direct HTTP call)
          ── audit ─────────► append-only log (who, what, when, result)
```

- A **re-run is a re-enqueue** to the processing queue with the original message ID, so the
  idempotent handler dedupes and processing goes through the normal retry/DLQ path again.
- Auth via Entra ID, a "replayer" role, and a managed identity to the queue. No shared function keys.
- If they adopt Durable Functions for some flows, the console can also call the Durable HTTP
  management API (status, terminate, restart) **⚠ verify** (rewind/restart availability per
  backend). For Logic Apps (option D) "resubmit" is built in.
- Turn it into a **supported internal product**: in the repo, through the pipeline, with tests.
  This is a good Day 3 lab extension.

---

## 4. New Relic as the log store

The decision is sound: one place to look is worth more than the perfect tool. Refine it rather
than reopen it.

| Do | Don't |
|---|---|
| Send **logs as logs** (OTel logs → New Relic Logs) with `trace.id`/`span.id` attached ("logs in context"), so a trace shows its logs and a log links to its trace. | Stuff log lines into one span's attributes/events ("one call, one span, one send"). That hits size limits and makes traces meaningless. |
| Structured JSON fields: `integration`, `parsable.task_id`, `sap.doc_no`, `plant`, `outcome`, `error.type`. These become support's search keys. | Free-text messages that need regex to find a task. |
| Keep **payloads in Blob** with a lifecycle policy, and log only the `payload.blob_uri` + a hash. | Log full payloads (cost, PII, truncation). |
| Pick **one** backend of record. Reduce App Insights to what AEP/platform requires (or sample it hard), so Heineken stops paying twice for the same data. | Run App Insights and New Relic at 100% in parallel "just in case". |
| Agree on retention per data type (New Relic plan retention **⚠ verify**). The audit/replay need is served by Blob + DLQ, not by log retention. | Rely on logs for anything that must survive longer than the telemetry retention. |
| Alert on **SLO burn rate** per integration flow plus DLQ depth > 0. | Alert on every logged error. |

Non-prod: the 175k executions/month on a Dev environment "with no integrations" is likely
timers or health probes. Measure it, then cut or sample it. It is telemetry cost with no
information.

---

## 5. Retries, DLQ and replay

### 5.1 Layers of retry (each one has a job)

| Layer | Mechanism | Use for | Notes |
|---|---|---|---|
| **0. Caller** | Parsable: whatever the webhook contract says (an ask to Parsable, §0.1). Solace RDP: redelivers every non-success response and every answer slower than the wait time (default 30 s), unlimited by default, then DMQ. | Getting the event to us at all | Return **2xx only after the event is durably stored** (Parsable leg) or processed idempotently (Solace leg). Return 5xx to make Solace retry. |
| **1. In-process** | `tenacity`-style retry with exponential backoff + jitter, short total budget (seconds), only on transient errors (timeouts, 429, 503) | Flaky outbound HTTP to SAP/Parsable/Databricks | Never retry 4xx validation errors. Respect `Retry-After`. Total time must stay well below the function timeout. |
| **2. Trigger-level** | Queue triggers: Storage Queue `maxDequeueCount` (default 5) → `<queue>-poison`. Service Bus `MaxDeliveryCount` (default 10) → DLQ. Functions host retry policies exist only for *some* triggers (Timer, Event Hubs, Kafka, Cosmos DB), **not HTTP** **⚠ verify**. | Minutes-scale retries without blocking anyone | This is why ingress must become *HTTP → queue → processor*. An HTTP trigger has no retry of its own. |
| **3. Delayed retry** | Service Bus scheduled messages, or Storage Queue `visibilityTimeout` on re-enqueue, with backoff of 1 m → 5 m → 30 m | SAP maintenance windows, long downstream outages | Keep attempt count in message properties. |
| **4. Orchestration** | Durable Functions `call_activity_with_retry` with a retry policy per step. Compensation steps for partial failure. | Multi-step flows that must complete or be undone | State and history in the existing Storage account. |
| **5. Human** | DLQ/poison → ops webapp → inspect → fix data/config → re-enqueue | Poison messages, bad data from BAs' missing requirements | Alert when DLQ depth > 0. Each DLQ item links to the trace + payload. |

### 5.2 Reference pattern: Accept → Store → Enqueue → Process → Dead-letter → Replay

This is the **Parsable → SAP** leg. On the SAP → Parsable leg Solace already plays the
queue and the DLQ (§0.1), so the handler there is the "processor" part only: idempotent,
fast, version-checked.

```
Parsable applet/webhook ─┐
                         ▼
             [ingress fn: HTTP]  validate schema · compute idempotency key
                         │        write payload → Blob (claim-check)
                         │        enqueue {msg_id, key, blob_uri, traceparent}
                         │        return 202 (fast, < 1 s)
                         ▼
                  [queue: tm-<flow>]
                         ▼
             [processor fn: queue trigger]  dedupe on key → call SAP/Parsable/Databricks
                    │            │           (layer-1 retries inside)
                 success      fail × N
                    │            ▼
                    │     [poison/DLQ] ──► alert ──► ops webapp ──► re-enqueue
                    ▼
            record outcome (idempotency store), emit span + business event
```

- **Idempotency key:** natural keys first (`parsable.task_id + event_type + revision`,
  SAP document number). Store processed keys in Table Storage (existing account) with a TTL. Use
  conditional insert, and treat "already exists" as success.
- **Trace context** rides in the message (`traceparent` property), so ingress and processor
  are one trace even across a retry hours later (use span links for replays).
- **Ordering:** most Parsable events don't need it. Where they do (same task updated twice),
  use Service Bus sessions keyed by task ID, or a revision check in the handler.

### 5.3 Which queue for the Parsable intake?

| Option | What it adds | DLQ / poison | Good enough for TM? |
|---|---|---|---|
| **Azure Storage Queues** (in the *existing* Storage account) | Nothing new: the account they use for Blob | Poison queue after `maxDequeueCount` | **Yes, as step 1.** 64 KB message limit is fine because payloads go to Blob. No sessions/ordering, no scheduled delivery (use visibility timeout). |
| **TM-owned queues on Solace** | Queues on the existing broker (Solace team) | Dead message queue, max redelivery | Good if the Solace team will own more queues: the intake publishes to Solace and an RDP pushes to the processor, the path the SAP leg already uses. Ordering only with one RDP connection. |
| **Azure Service Bus** (Standard/Premium) | A new Azure service, via RFC (Day 2 lab) | Built-in DLQ with reason/description, scheduled messages, sessions, duplicate detection | **Target state.** Best tooling for DLQ inspection/resubmission (portal Service Bus Explorer **⚠ verify** re-send support). |
| **Event Grid** | New service | Dead-letter to Blob, retries up to 24 h | For fan-out of events, not work queues. Optional later. |
| **Kafka / Event Hubs** | New service | No DLQ semantics out of the box | **Not recommended**: wrong fit for low-volume, per-message business processing. |

**Suggested path:** Storage Queues + Blob claim-check + Table idempotency store **now** (nothing
new to run, proves the pattern) → Service Bus via RFC once the value is visible (DLQ depth
dashboards, replay counts) → Durable Functions for the 2–3 flows that are true multi-step
transactions.

### 5.4 Failure scenarios to walk through on Day 3

| Scenario | Today | With the pattern |
|---|---|---|
| SAP down for 20 min | Parsable calls fail. Someone re-runs from the webapp later, maybe twice. | Ingress still returns 202. Processor retries with backoff, drains after recovery, no human needed. |
| Deploy replaces the app mid-request | In-flight HTTP calls lost silently | Messages stay in queue (not deleted until success), reprocessed by the new version |
| Bad payload (missing field BAs didn't specify) | Exception in logs. Re-run fails again. | Validation at ingress → 4xx to caller (if sync) or DLQ with reason. Fix mapping, deploy, re-enqueue. |
| Parsable sends the same event twice | Duplicate SAP posting | Idempotency key → second one is a no-op |
| Payload > New Relic attribute limit | Truncated, replay impossible | Full payload in Blob, URI in telemetry |
| Timer on Dev runs 175k times/month | Cost + noise | Found via `service.name`/trigger breakdown. Removed or reduced. |

---

## 6. Reference flow: "ready to ship" → carrier booked

The flow the business cares about most, and the one where **order matters**:

1. On site, someone marks in **Parsable** that a production run is finished and ready to ship.
2. TM sends it to **SAP** (through Solace), and SAP creates the delivery.
3. In SAP, logistics books a carrier (DHL, FedEx, …). This can take minutes or days.
4. The carrier and the pickup details come back to **Parsable** (through Solace), so the site
   sees who collects the beer and when.

"Every interaction in Parsable ends up in SAP, and back" means, for this flow: **no ready-to-ship
event is lost, none is sent twice, the carrier never shows up in Parsable before SAP knows the
shipment, and a shipment that is stuck is noticed by someone.**

Given: the Solace ↔ SAP leg works and is treated as reliable. The weak points are on our side:
the HTTP call from Parsable, the processing in Functions, and the time in between.

### 6.1 One Durable orchestration per shipment

```
Parsable ──HTTP──▶ [intake]  start orchestration, instance id = business key   ──▶ 202
                                     │
                   ┌─────────────────▼──────────────────────────────────────────────┐
                   │ orchestration  ship-<plant>-<production order>                  │
                   │  1. create SAP delivery request (activity, retry with backoff)  │
                   │  2. update Parsable: "sent to SAP, delivery 80012345"           │
                   │  3. wait for event CarrierBooked  (timer: alert after 24 h)     │
                   │  4. update Parsable: "DHL, pickup Tue 14:00"                    │
                   └─────────────────▲──────────────────────────────────────────────┘
                                     │ raise event CarrierBooked
SAP ──Solace (RDP)──▶ [sap intake]  ─┘  2xx only after the event is persisted, else Solace redelivers
```

Why this shape fits:

- **Order per shipment comes for free.** One instance per shipment runs its steps in sequence.
  A `CarrierBooked` event that arrives early is buffered by the instance until step 3 waits
  for it **⚠ verify for the Python SDK**. Different shipments run in parallel. No Service Bus
  sessions, no new Azure service.
- **Duplicates are harmless.** The instance id *is* the business key. A second "ready to ship"
  for the same production order finds the running instance and returns 202 without starting
  another. SAP gets the Parsable reference as its external reference, so a retried create
  can be detected on the SAP side as well.
- **Retries live in one place.** `call_activity_with_retry` per step with backoff (e.g. 30 s,
  growing, ~8 attempts), so a 20-minute SAP or Parsable outage heals by itself. After the last
  attempt the instance fails *with its input and history kept*: that is the DLQ for this flow.
- **Waiting days costs nothing.** A durable timer and an external event don't hold a running
  Function; the state sits in the Storage account they already have.
- **"Where is shipment X?" is one lookup.** The instance status (custom status per step) answers
  it, for devs and for their ops webapp, without searching New Relic.

Sketch (Python v2 programming model, not tested):

```python
import azure.durable_functions as df
from datetime import timedelta

bp = df.Blueprint()
RETRY = df.RetryOptions(first_retry_interval_in_milliseconds=30_000, max_number_of_attempts=8)


@bp.orchestration_trigger(context_name="ctx")
def ship_order(ctx: df.DurableOrchestrationContext):
    order = ctx.get_input()  # keys + payload reference
    ctx.set_custom_status({"step": "sending_to_sap"})
    delivery = yield ctx.call_activity_with_retry("create_sap_delivery", RETRY, order)
    yield ctx.call_activity_with_retry(
        "update_parsable", RETRY, {**order, "status": "sent_to_sap", "delivery": delivery}
    )

    ctx.set_custom_status({"step": "waiting_for_carrier", "delivery": delivery})
    booked = ctx.wait_for_external_event("CarrierBooked")
    while True:
        timer = ctx.create_timer(ctx.current_utc_datetime + timedelta(hours=24))
        winner = yield ctx.task_any([booked, timer])
        if winner == booked:
            timer.cancel()
            break
        yield ctx.call_activity("alert_no_carrier", {**order, "delivery": delivery})

    yield ctx.call_activity_with_retry(
        "update_parsable", RETRY, {**order, "status": "carrier_booked", "carrier": booked.result}
    )
    ctx.set_custom_status({"step": "done", "carrier": booked.result})
```

### 6.2 Edge cases to decide with them

| Case | Proposal |
|---|---|
| Carrier changed after booking (DHL → FedEx) | Keep the instance alive until "picked up" (wait for `CarrierChanged` / `PickedUp` in a loop), or let a small handler update Parsable directly with a **revision check** (SAP change timestamp, ignore older). |
| Carrier booked in SAP for a shipment we never saw (manual SAP entry) | SAP intake returns 404 → Solace retries a few times → Solace dead-message queue → alert. Ops decides whether to start an instance in "SAP-initiated" mode. |
| Parsable webhook never fired | Only reconciliation catches it (§6.3). |
| Bad data (missing plant, unknown material) | Validate in the intake and reject with 4xx before starting anything. Parsable shows the error to the user on site, which beats a silent failure in SAP. |
| Burst at shift change | The intake only starts instances. `maxConcurrentActivityFunctions` in `host.json` caps parallel SAP calls; the rest waits in the Durable queues. |

### 6.3 Reconciliation: the safety net

A timer function, hourly:

- Parsable items marked ready to ship in the last 48 h **without an instance** → start one
  (safe: the instance id makes it idempotent).
- Instances waiting for a carrier longer than the agreed time → **business alert** to
  logistics. This is useful to them, not only to IT.
- SAP shipments with a carrier but no instance → list for ops (the orphans above).

The number of gaps it finds is a metric; it should go to zero and stay there.

### 6.4 What it costs them

- **Deploys:** instances live for hours or days, so a deploy must not change the step order of
  an orchestrator that has running instances. Breaking change → `ship_order_v2`; new shipments
  start there, old ones drain. With slots, each slot needs its **own task hub name**, or the
  staging slot picks up Prod work **⚠ verify**. Both belong in the Day 2 pipeline.
- **Rules for orchestrator code:** deterministic only. No `datetime.now()`, no I/O, no random
  in the orchestrator; all of that goes into activities.
- **Ops webapp:** list instances by status, show the history, and offer "raise event",
  "restart" and "terminate" instead of "re-run the function from New Relic".
- **Load:** at their volume the default Storage backend is enough. Durable Task Scheduler is
  the next step if it ever isn't **⚠ verify**.

---

## 7. Where this lands in the training

| Topic | `v3-training.md` slot |
|---|---|
| §2 version stamp, env tags, ADO Environments | Day 2 Lab 3 (pipeline), Day 1 ADR-001 |
| §2.3 local replay loop | Day 2 testing session (replaces "dead Dev") |
| §3 ops console redesign | Day 3 reliability session + Lab 8 |
| §4 logs in context, single backend | Day 3 Lab 6/7 |
| §5 retries/DLQ/queues | Day 3 reliability session + Lab 8, Day 2 Lab 5 (RFC for Service Bus) |
| §1 compute options | Day 3 decision workshop (ADR-004) |
| §6 ready-to-ship flow (Durable, ordering, reconciliation) | Day 3 reliability session; the Lab 8 stretch becomes this flow |

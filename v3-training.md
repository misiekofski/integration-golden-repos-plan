# Heineken Task Management — DevOps Evolution Training (v3)
## 3 days: from "branches as environments" to "build once, promote, observe"

**Audience:** Task Management team (CP — Connected Production, CQ — Connected Quality):
7 developers who also do support, deployment and test, plus the Quality Lead. The Product
Owner and the functional leads (NL) should join the Day 1 morning and the Day 3 closing session.
**Format:** ~35% workshop/discussion on *their* system, ~50% hands-on, ~15% theory.
**Source:** kick-off meeting notes and screenshots ([`client/kickoff-meeting-notes.pdf`](client/kickoff-meeting-notes.pdf))
and their architecture diagram ([`client/architecture-tech-stack.png`](client/architecture-tech-stack.png)).
This replaces the generic assumptions of the earlier drafts.
**Hands-on material:** [`training/`](training/README.md) (Day 1 ready).

> **The thesis of the training:** the team's tooling is fine (Azure Functions, Azure Pipelines,
> Key Vault, New Relic). Their *workflow* copies their org chart and their approval chain
> (Conway's Law). We will not teach generic DevOps. We will redesign **their** flow with them and
> leave with a 90-day plan they can defend in front of the platform team (AEP).

---

## Glossary

| Term | Meaning |
|---|---|
| TM | Task Management, the client team. Two areas: CP (Connected Production) and CQ (Connected Quality). |
| AEP | Analytics Enablement Platform, Heineken's platform team: owns the Azure subscriptions, the Azure DevOps organization and the service connections. |
| PO | Product Owner. |
| NL | Business acceptance in the Netherlands (functional leads). |
| Acc | Acceptance environment (also called UAT), where the business accepts a change before Prod. The material uses "Acc". |
| ADR | Architecture Decision Record: one decision per page, with context and consequences. |
| RFC | Request for Comments: the one-page written request to AEP (e.g. for a queue). |
| DORA | The four delivery metrics from DevOps Research and Assessment. |
| IaC | Infrastructure as Code. At this client: Terraform. |
| SKU | The Function App plan (Consumption, Flex Consumption, Premium, Dedicated). |
| SLO / SLI | Service level objective / the indicator that measures it. |
| DLQ | Dead-letter queue: where messages go after processing fails too many times. |

---

## 0. What we learned in the meeting (current state)

### 0.1 The system

| Area | Current state | Source |
|---|---|---|
| Front-end | **Parsable** (external SaaS, connected-worker UI). API access only, no access to its code. Integrates via **Applets** (send JSON with dynamic tags to a URL, which is a Function endpoint) or **Webhooks**. | p.1, p.3 |
| Compute | **~70 Azure Functions in one Function App per environment**, each with its own HTTP endpoint, Python 3.12. Started as VS Code deployments. | p.2 |
| ERP | ~¾ of integrations involve **SAP**, through **Solace** (enterprise messaging). Each integration needs domain knowledge, and BAs don't bring complete requirements. | p.2 |
| Data | Two-way connection with **Databricks**. Power BI for visualisation. **Blob Storage for files, logs and unstructured data.** | p.2–3 |
| Secrets | Key Vault per environment. | p.2 |
| Observability | App Insights **and** New Relic (OTel). Custom `new_relic_tracer` creates **one call, one span, one export**, at 100% sampling, used **mainly to collect logs**. New Relic dashboard per environment. | p.6–7 |
| Source control | **Monorepo owned by AEP** (platform team). Task Management has one folder, other teams own the rest. Repo rules block the team. The team's own verdict: *"monorepo: no gains"*. | p.3, p.6 |
| Environments | 4 Function Apps (`hei-aep-gsc02-{d,t,a,p}-we-fapp-01-tm01`) on **2 subscriptions they don't own**: `HEI-AEP-NGSC02-1` (Dev, Test) and `HEI-AEP-PGSC02-1` (Acc, Prod). | p.4 |
| Branches | Long-lived `taskmanagement/{development,test,acceptance,release}` plus `main` = Prod. Flow: `feature → Dev → Test → QA → ACC → Release → main`, with **"selective promotion"**. Hotfix flows backwards: `hotfix → main → ACC → QA → Test → Dev`. | p.5–6 |
| Pipeline | On `main`: **syntax check only, no tests**. **The whole repo is zipped** and deployed, and the entire app is replaced. *"The current pipeline hit problems."* | p.5 |
| Testing | **Tosca** automated integration tests, starting from **Test**. **Dev is "dead"**: no integrations connected there. | p.4 |
| Release | CP/CQ Release Management in Confluence (calendar, flow, notes, newsletter). **No release windows.** Process for "what goes when" not settled. | p.6 |
| Org | PO Task Management → Functional Lead Production / Quality (NL) → Production Lead / Quality Lead → 7 devs. Digital & Technology Manager on the side. | p.1 |

**Numbers from their New Relic dashboard (last month):** Function executions: Prod 409k,
Dev 175k, Test 149k, Acc 145k. Business function count: Prod 282k, Dev 44.9k, Acc 15.3k,
Test 11.8k. Availability is between 99.9% and 100% across environments.

### 0.2 What they asked for (their words, in priority order)
1. Observability: standards, spans, traces.
2. Azure Functions + Databricks.
3. API-to-API calls.
4. Azure infra: how to connect serverless with Azure Functions.
5. Queueing and retries. (Kafka was the trainer's idea, not a client ask; Solace is the broker.)
6. CI/CD: how to do it right.
7. Subscription in DevOps (they can't manage it).
8. ~~GraphQL~~: not used, so **dropped from the agenda**.
9. "Mostly the platform."
10. Open question from the meeting: *"Maybe it doesn't have to be Azure Functions? AIS? What else?"*

### 0.3 Our diagnosis: Conway's Law, applied too literally

> *"Organizations design systems that mirror their communication structure."*

| Org / approval structure | How it is mirrored in the system | Cost |
|---|---|---|
| AEP owns the platform, the repo and the subscriptions | Team is a folder in someone else's monorepo. Repo rules are written for everyone, so they fit nobody. Any new Azure service (e.g. a queue) needs a request to another team. | The team can't change its own delivery system. Innovation stalls at approval. |
| Hand-offs: dev → tester → Quality Lead → business acceptance (NL) → release manager | **One long-lived branch per hand-off**: development, test, acceptance, release, main. | Each hand-off is a merge. Code drifts between branches. "Selective promotion" means cherry-picks, so **what was accepted is not byte-for-byte what reaches prod**. Hotfixes are merged backwards through 4 branches. |
| Two subscriptions = "non-prod" vs "prod" owners | Env pairs (D+T / A+P) split by subscription, not by purpose. | Permissions, service connections and policies are different on each side, so "works in Test" says little about Acc. |
| One team, one Function App | 70 functions, 1 deployment unit, whole-repo zip. | Every change redeploys everything. Blast radius = everything. No independent release of CP vs CQ. |
| Logs are what support people look at | Tracer is a log shipper. Logs also go to Blob. | Spans don't describe the flow. Parsable → Function → Solace → SAP isn't one trace. |

**The training uses the *Inverse Conway Maneuver*:** decide the system shape we want
(independent, observable deployment units, one trunk, promoted artifacts), then change the
team interfaces (with AEP, QA and the business) so that shape can survive. Vocabulary
from *Team Topologies*: TM = **stream-aligned team**, AEP = **platform team** that should
offer **X-as-a-Service** (a paved road), and we act as a temporary **enabling team**.

---

## 1. Target state we will argue for

This is a proposal to debate in the room, not a mandate. It describes the target state, and
each item has a first step the team can take on its own, plus the steps that involve AEP.

| # | Change | First step (the team alone) | Steps with AEP |
|---|---|---|---|
| T1 | **One trunk in TM's own repo.** TM leaves AEP's monorepo (history-preserving split). `main` + short-lived feature branches (< 2 days), PR into `main`. Environment branches are retired. | Freeze `taskmanagement/test` & `development`. Split the TM folder into a new repo with history (`git subtree split` / `git filter-repo`). | Create the TM repo (AEP administers the Azure DevOps org) and give TM admin rights on it. Remove TM from AEP's pipeline after migration. |
| T2 | **Build once, promote the same artifact** Dev → Test → Acc → Prod via a multi-stage YAML pipeline with Azure DevOps *Environments* + approvals. | TM's own pipeline in TM's repo, zipping **only TM code**. Branch policies set by TM (repo admin). Environments and approvals owned by TM's team leader. | Service connections per env (ideally workload identity federation); authorize TM's pipeline on them, on Environments and on the agent pool |
| T3 | **Decouple deploy from release.** Feature flags replace "selective promotion". Unfinished work ships dark. | App-setting flags (Key Vault-backed) read via one small `flags.py`. | Azure App Configuration (later) |
| T4 | **Real CI gates on every PR:** ruff, mypy, pytest, contract tests on Parsable/Solace payloads. Tosca runs as a gate *after* deploy-to-Test. | Add the stages. Tests start with the 5 most-changed functions. | — |
| T5 | **Split the deployment unit** by bounded context: e.g. `tm-parsable-ingress`, `tm-sap-sync`, `tm-cp`, `tm-cq`, `tm-databricks`. | Group the 70 functions into Blueprints by domain inside the *same* app first. | New Function Apps |
| T6 | **Safe deploys:** run-from-package + staging slot + swap (or Flex Consumption rolling update) with smoke test and auto-rollback. | Turn on `WEBSITE_RUN_FROM_PACKAGE`, add a post-deploy smoke test. | Plan SKU supporting slots |
| T7 | **Observability by design:** OpenTelemetry spans per outbound call (SAP, Parsable, Databricks, Solace) with W3C context propagated through messages, logs correlated by `trace_id`, one backend of record, SLOs per *integration flow*. | Replace `new_relic_tracer` internals, keeping its public API. | — (New Relic already there) |
| T8 | **Reliable ingress:** accept Parsable/Solace calls fast, then queue, idempotent processing, DLQ + replay. Payloads archived in Blob (claim-check), not logs. | Idempotency key + Blob payload archive inside the existing Function. | Service Bus *or* a Solace queue owned by TM |
| T9 | **Infra & access as code:** the team's resources described in Terraform in TM's own repo (`infra/`). New-service requests become **PRs + a one-page RFC**, not tickets. | Write the RFC for T8's queue during the training. | Review & apply |
| T10 | **Environments that earn their cost:** Dev becomes local (emulators + recorded payloads) and/or ephemeral. Fixed envs: Test (Tosca), Acc, Prod. | Local dev kit with Azurite + Parsable/SAP stubs. | Decommission Dev app (later) |
| T11 | **"What's deployed where" without env branches.** The env branches exist so devs can "inspect the code per environment" (their own slide). Replace that with a version stamp in the artifact, a `/_meta/version` endpoint, moving `env/<name>` git tags, ADO Environments history, and `service.version` on all telemetry. | Stamp `version.json` + app settings in the pipeline. | None: TM grants its build service the tag permission itself (repo admin) |
| T12 | **Turn their ops webapp into a supported console.** Keep its UX. Failures come from the DLQ/poison queue (not reconstructed from New Relic). Re-run = re-enqueue to an idempotent handler, with audit and Entra auth. | Point "re-run" at a Storage Queue instead of a direct HTTP call. | — |

Explicit non-recommendations:
- **No Kafka.** Solace already gives queues, topics, guaranteed delivery and dead-message
  queues, and it is already approved. Adding Kafka would add a second broker with a second owner.
- **No "rewrite off Functions" now.** See Day 3 §3.5: we make the compute target a
  deployment detail first (ASGI/Blueprint core, as in `repos/golden-rest-python`, ADR 0001), so
  a later move to Container Apps is cheap *if* evidence demands it.
- **No new Azure service for step 1 of reliability.** Storage Queues (poison queue), Table
  Storage (idempotency) and Durable Functions state all run on the Storage account they already
  have. Service Bus comes via RFC once the pattern has proven its value.
- **Decided (2026-12-22): TM leaves the monorepo.** TM gets its own repo in AEP's Azure DevOps organization (AEP
  creates it) and builds and owns its pipeline, so the team learns by running it. This is the Inverse Conway move: change
  the team boundary so the delivery system can change. AEP keeps what only a platform can give:
  subscriptions and service connections, and (optionally) a "Required template" check on its service
  connections if it wants to enforce policy. TM's team leader owns the Environments and approvals. Migration: split the
  `taskmanagement/` folder with history, freeze the old folder, AEP removes TM from its pipeline.

---

## 2. Pre-work (2 weeks before)

**From Heineken (ask in one email; the Day 1 workshop depends on it):**
1. The current `azure-pipelines.yml` for TM + the repo's branch policies (screenshot OK).
2. List of the ~70 functions: name, trigger type (HTTP/timer/other), caller (Parsable applet,
   webhook, Solace RDP, Databricks, timer), owner (CP/CQ), last-changed date.
3. **One real change's timeline:** from ticket to Prod, with the dates it hit each branch.
   Two would be better: a normal change and a hotfix.
4. The `new_relic_tracer` module and one example trace/log from New Relic.
5. How Solace reaches the Functions (REST Delivery Point → HTTP? polling? something else?).
6. Function App plan SKU per environment (Consumption / Flex / Premium / Dedicated).
7. What runs 175k times/month on **Dev**, which "has no integrations"? (likely timers or health
   checks, which cost money and add noise).
8. Contacts at AEP who can join a 45-min slot on Day 2 afternoon (subscription/RFC session).

**From us (trainer prep):**
- Add an **Azure Pipelines** variant of `.github/workflows/reusable-python-service.yaml` to the
  golden repo (D1 chose GitHub Actions; this client is on Azure Repos + Pipelines).
- A "Heineken-shaped" lab repo: a Function App with ~8 functions across 3 domains (Parsable
  ingress, SAP sync via a Solace stub, Databricks call), reproducing their 4-branch model and
  whole-repo zip, so the Day 1 pain is felt on a neutral codebase.
- Parsable applet + webhook payload samples (from them, sanitised) → contract fixtures.
- Per-participant resource groups (see `docs/00-decisions.md` D6) **or** a fallback local-only
  track (Azurite, Functions Core Tools, OTel collector → console/Jaeger) if Heineken can't
  provide a sandbox.

---

## 3. Agenda

### Day 1 — See the system: flow, Conway, and the branch model

**Goal:** the team describes its own delivery system with numbers and agrees on the target
branching/promotion model. PO + functional leads attend until lunch.

| Time | Session | Type |
|---|---|---|
| 09:00–09:30 | **Opening.** Their 10 asks mapped to the 3 days. Ground rules: we change workflows, not people. | Talk |
| 09:30–10:30 | **Value Stream Mapping of one real change**, using the pre-work timeline. Steps, wait times, hand-offs, rework (cherry-picks, back-merges of hotfixes). Output: lead time, % waiting, number of merges per change. | Workshop |
| 10:30–10:45 | Break | |
| 10:45–11:30 | **Conway's Law & Team Topologies, applied to them.** The §0.3 table on the wall. Stream-aligned vs platform team, interaction modes, "thinnest viable platform". What AEP *should* provide as a service (paved road) vs what TM must own. | Theory + discussion |
| 11:30–12:30 | **Why environment branches fail.** Drift, "what we tested ≠ what we shipped", hotfix back-merges. Trunk-based development, release branches cut from tags (only if needed), feature flags as the replacement for selective promotion. **DORA metrics** as the scoreboard (deploy frequency, lead time, change failure rate, MTTR), with a baseline taken from the VSM. | Theory |
| 12:30–13:30 | Lunch | |
| 13:30–15:00 | **Lab 1 — Feel it, then fix it.** On the Heineken-shaped lab repo: (a) push 3 features + 1 hotfix through the 4-branch model with selective promotion and watch drift appear (`git diff taskmanagement/acceptance main`). (b) Same work on trunk with a flag for the unfinished feature. (c) Compare: merges, conflicts, "which commit is in prod?". | Hands-on |
| 15:00–15:15 | Break | |
| 15:15–16:15 | **Lab 2 — What actually happens on deploy.** Zip deploy vs run-from-package (`WEBSITE_RUN_FROM_PACKAGE`), what "replacing the whole app" does to in-flight executions, slots + swap (warm-up, sticky settings), Flex Consumption's model. Live: deploy a whole-repo zip vs a TM-only artifact, and compare size, cold start and blast radius. *(Answers their meeting question "check how Azure swaps the whole package".)* | Demo + hands-on |
| 16:15–17:00 | **Decision round 1:** the team writes **ADR-001 Branching & promotion model** (from §1 T1–T3) and lists what must be negotiated with AEP. | Workshop |

**Day 1 deliverables:** VSM with baseline DORA numbers · ADR-001 branching & promotion ·
list of AEP asks · drift demo they can show their managers.

---

### Day 2 — Ship safely: pipeline, quality gates, releases, subscription

**Goal:** a working multi-stage Azure Pipeline that builds the TM artifact once and promotes
it, plus a release process that doesn't need branches, plus an RFC that unlocks a queue.

| Time | Session | Type |
|---|---|---|
| 09:00–09:15 | Recap, ADR-001 open questions | |
| 09:15–10:00 | **Own repo, own pipeline.** TM's repo and branch policies, artifact = TM code + locked deps only, how AEP can still enforce policy without owning the pipeline ("Required template" check on its service connections), Environments + approvals + checks (Quality Lead → Acc, PO/functional lead → Prod), workload identity federation service connections (no secrets), versioning (`yyyy.mm.dd.n` or semver + git tag). | Theory |
| 10:00–12:00 | **Lab 3 — Build once, promote many** ([`training/day2/lab3-pipeline.md`](training/day2/lab3-pipeline.md)). Write `azure-pipelines.yml`: PR stage (ruff, mypy, pytest, contract tests) → Build (zip, publish artifact, tag) → Dev → Test (+ trigger Tosca, wait for result as a gate) → Acc (manual approval) → Prod (approval + slot swap + smoke test + auto-rollback). **Every deploy stamps `version.json`, moves the `env/<name>` tag and posts a New Relic deployment marker**, so at the end `git checkout env/acc` and `curl …/_meta/version` agree. Checkpoint branches for people who fall behind. | Hands-on |
| 12:00–13:00 | Lunch | |
| 13:00–13:45 | **Testing pyramid for integrations without a live Dev.** Unit (pure Python services), contract tests on Parsable applet/webhook JSON and Solace message schemas (Pydantic + JSON Schema fixtures), local run with Azurite + stubs (Prism/WireMock from recorded payloads), Tosca kept for end-to-end in Test/Acc. Fixing the BA gap: an **"integration definition of ready"** (sample payloads, field mapping, error cases, SAP owner) before dev starts. | Theory + demo |
| 13:45–14:45 | **Release ≠ deploy.** Feature flags (`flags.py` over app settings → App Configuration later), a release calendar that becomes a *feature-enablement* calendar, auto-generated release notes from PRs/work items for the CP/CQ Confluence pages, hotfix = PR to `main` + fast-path pipeline (same gates, shorter approvals), rollback = redeploy previous artifact or swap back. **Lab 4** ([`training/day2/lab4-release.md`](training/day2/lab4-release.md)): ship a feature dark to Prod, enable it per site/plant, roll back by flag. | Theory + hands-on |
| 14:45–15:00 | Break | |
| 15:00–15:45 | **Working without owning the subscription (with AEP if possible).** Landing zones, what to ask for instead of "our own subscription": a TM-owned resource group with Contributor, an Azure Policy-backed allow-list of services, budget alerts, a time-boxed **sandbox subscription** for innovation. IaC (Terraform) for TM resources in TM's own repo, so changes are reviewable PRs. AZ-305 framing for the team's own architecture decisions. | Discussion |
| 15:45–16:45 | **Lab 5 — Write the RFC that unlocks a queue** ([`training/day2/lab5-rfc.md`](training/day2/lab5-rfc.md)). First, the pattern per flow: plain HTTP, queue, Durable or timer (most flows need a queue, few need Durable). Then the one-page template: problem (lost/duplicate Parsable events, retries), options (Service Bus vs TM-owned Solace queue vs Storage Queue), cost estimate, security (managed identity, private endpoint), ops ownership, rollback. Plus the Terraform PR. Peer-reviewed in the room, then sent to AEP. | Hands-on |
| 16:45–17:00 | **Decision round 2:** ADR-002 pipeline & release · ADR-003 environment strategy (retire/repurpose Dev, §1 T10). | Workshop |

**Day 2 deliverables:** working `azure-pipelines.yml` + templates · flags module · release &
hotfix runbook (1 page) · integration definition-of-ready · RFC + IaC PR for the queue ·
ADR-002, ADR-003.

---

### Day 3 — Run and evolve: observability, reliability, platform choice

**Goal:** one end-to-end trace Parsable → Function → Solace/SAP → Databricks, SLOs per
integration flow, a reliable ingress pattern, and an evidence-based answer to *"should this
still be Azure Functions?"*. PO + functional leads join for the 16:00 closing.

| Time | Session | Type |
|---|---|---|
| 09:00–09:15 | Recap | |
| 09:15–10:15 | **Their tracing today vs what it should be.** Walk through `new_relic_tracer`: one span per invocation used as a log bucket. Target: root span per request/message, **child spans per outbound call** (SAP via Solace, Parsable API, Databricks, Blob, Key Vault), semantic-convention attributes, span events for business milestones, **logs correlated by `trace_id`/`span_id` and not stuffed into spans**. W3C `traceparent` propagated in HTTP headers *and* Solace message user properties. **One backend of record** (New Relic, since the dashboards live there) via OTLP. App Insights only where the platform needs it, so there's one source of truth. | Theory |
| 10:15–12:15 | **Lab 6 — One trace across the flow** ([`training/day3/lab6-tracing.md`](training/day3/lab6-tracing.md)). Using `packages/integration-platform/.../observability.py` as the reference: re-implement `new_relic_tracer` on the OpenTelemetry SDK *keeping its public API* (so 70 functions don't change). Propagate context through a Solace/queue stub. See the waterfall in Jaeger locally and in New Relic if available. Stretch: span links for batch/fan-out (Databricks). | Hands-on |
| 12:15–13:15 | Lunch | |
| 13:15–13:50 | **Signals that matter.** New Relic as the single place for logs is a good decision, so refine it: logs as logs with `trace.id` (logs in context), not inside spans. Structured search keys (`parsable.task_id`, `sap.doc_no`, `plant`). Payloads in Blob, not in logs. App Insights reduced so they don't pay twice. Sampling: at ~10 executions/min in Prod, **100% is affordable**, so keep it and cut noise instead (non-prod timers, logs-to-Blob). SLIs per **integration flow** ("a Parsable task completion is posted to SAP within 5 min, 99.5%") instead of per-Function availability. Burn-rate alerts + DLQ depth > 0. **Lab 7 (short)** ([`training/day3/lab7-slo.md`](training/day3/lab7-slo.md)): SLI computed on simulated data, NRQL for one SLI + one burn-rate alert. | Theory + hands-on |
| 13:50–15:00 | **Retries, DLQ, replay, and their ops webapp.** Five layers of retry: caller (Parsable/Solace RDP), in-process with jitter, queue trigger (poison/DLQ), delayed retry, Durable orchestration. Why HTTP triggers have no retry, and why ingress becomes *HTTP → Blob + queue → processor*. Idempotency keys (Parsable task ID, SAP document number). **Lab 8** ([`training/day3/lab8-reliable-intake.md`](training/day3/lab8-reliable-intake.md), a simulator: SAP outage, duplicates, bad payloads, deploy, burst): convert one Parsable endpoint to Accept → Store → Enqueue → Process on Storage Queues (no new service). Kill the "SAP" stub and watch retries, then the poison queue. Re-run from a minimal ops-console endpoint that re-enqueues, and watch the duplicate get deduped. Stretch: the ready-to-ship → carrier-booked flow as a Durable orchestration per shipment (`v3-architecture-options.md` §6): kill SAP mid-flow, send the carrier event early, send a duplicate. *(Their asks 3 and 5. Reference: `v3-architecture-options.md` §3, §5, and `training/reference/retry-strategy-deep-dive.md`.)* | Theory + hands-on |
| 15:00–15:15 | Break | |
| 15:15–16:00 | **"Does it have to be Azure Functions?" Decision workshop.** Score options against *their* criteria (approval cost, team skill, cold start, long-running SAP calls, 230s HTTP limit, cost at 400k exec/month, local dev, observability, per-domain deploy): **(a)** Functions as-is, **(b)** Functions split per domain + queue ingress, **(c)** Azure Container Apps (one image, KEDA scaling on queues, Jobs for batch), **(d)** Azure Integration Services: Logic Apps Standard + Service Bus + API Management as a stable façade for Parsable applet URLs. Scored **per kind of flow**, not for the whole app: the expected answer is a mix (queue-fronted Functions for most flows, Durable for the few stateful ones, timers for reconciliation). Expected outcome: **(b) now**, with **APIM** in front if AEP already runs it, and **(c)** as the documented exit, made cheap by a framework-agnostic core (golden repo ADR 0001). | Workshop |
| 16:00–17:00 | **Closing with PO + leads: 90-day roadmap.** Each ADR → owner → first step the team takes alone → steps with AEP. Baseline DORA numbers from Day 1 become the success metric. | Workshop |

**Day 3 deliverables:** OTel-based `new_relic_tracer` drop-in · end-to-end trace demo ·
SLO definitions for 3 flows + burn-rate alert · reliable-ingress reference on Storage Queues
(Lab 8) · ops-console re-run via re-enqueue · ADR-004 compute platform · 90-day roadmap.

---

## 4. 90-day roadmap template (filled in on Day 3)

| Window | Engineering | Process / org | AEP asks |
|---|---|---|---|
| **Weeks 1–2** | Own TM repo (history-preserving split) + TM pipeline with a TM-only artifact. PR gates (lint, type, tests). Run-from-package. Tracer swapped to OTel. | Freeze env branches for new work. Release notes auto-generated. Team leader sets up Environments `tm-dev`…`tm-prod` with approvals. | Create the TM repo with admin rights for TM; authorize TM's pipeline on the service connections. |
| **Weeks 3–6** | Promote one artifact Dev → Prod. Flags live. Smoke test + rollback. Contract tests for top 10 integrations. Tosca as a pipeline gate. | Delete `development`/`test`/`release` branches. Definition of ready with BAs. | Service connections with workload identity. |
| **Weeks 7–12** | Split the Function App by domain. Queue ingress for Parsable. SLOs + burn-rate alerts on 3 flows. Logs out of Blob. | Release calendar becomes a feature-enablement calendar. DORA review. | Queue RFC approved. TM resource group with policy allow-list. Sandbox subscription. |

---

## 5. Success criteria (measured, not ticked)

| Metric | Baseline (Day 1 VSM) | Target at 90 days |
|---|---|---|
| Long-lived branches for TM | 5 | 1 (`main`) |
| Lead time, merge → Prod | measure | < 1 week |
| Deploy frequency to Prod | measure | weekly or more, independent of release dates |
| Change failure rate | measure | < 15% |
| Time to roll back | measure | < 15 min (swap/redeploy previous artifact) |
| PRs with automated tests running | 0% (syntax only) | 100% |
| Artifact contents | whole monorepo | TM code + locked deps only |
| Integration flows traceable end-to-end in one trace | 0 | top 3 flows |
| Flows with an SLO + alert | 0 | 3 |
| New Azure service request turnaround | measure | RFC + PR reviewed within agreed SLA |

---

## 6. Open questions to confirm before Day 1

1. ~~How does Solace deliver to Functions today?~~ **Answered:** through a REST Delivery Point
   (HTTP push). Event order matters for the ready-to-ship → carrier flow
   (`v3-architecture-options.md` §6). The Solace settings are asks to the Solace owners below.
2. ~~Function App plan?~~ **Answered:** it can be any. On Flex Consumption they can buy
   Dedicated/Premium; on Dedicated they can move to Flex. The training teaches both paths: with
   slots (Premium/Dedicated) and without (Flex). The plan is the team's trade-off decision
   (ADR-004).
3. Does AEP run **API Management** already? (It makes Parsable applet URLs independent of how we
   split Function Apps.)
4. ~~Which IaC tool, and where does the IaC live?~~ **Answered:** Terraform, in TM's own repo.
5. Who is the release approver today for Acc and Prod? (This defines Environment approvals.)
6. Can we get a sandbox subscription/resource group for the 3 days, or do we run the local-only
   track?
7. Is the "QA" step in their documented flow a separate environment, or the Test environment
   with Tosca? (The screenshots show 4 envs but the flow lists 5 stages.)
8. Is Databricks calling Functions, Functions calling Databricks, or both? (Two-way, per notes.)
9. Their ops webapp: where does it get the payload for a re-run (New Relic logs? Blob?), how
   does it trigger the Function (HTTP + function key?), and who can use it? Ask for a 15-min demo.
10. ~~Do Parsable webhooks retry?~~ **Answered:** Parsable is the client's subcontractor and
    implements retry, signing and similar features when the business requires them. This is now
    an ask (webhook contract, below), not an unknown.
11. Storage Queues/Tables on the existing Storage account: is anything in AEP's Azure Policy in the
    way, or is it a normal RFC?
12. Which key links the two sides of the ready-to-ship flow (production order, batch, delivery
    number), and does SAP send the Parsable reference back with the carrier booking?
13. Can the carrier change after booking, and when is the flow "done" (booked or picked up)?
    How long may a shipment wait for a carrier before logistics should be alerted?
14. Can we query Parsable for "items marked ready to ship since time T" (needed for
    reconciliation)? What is the real peak per minute at shift change?
15. ~~Will TM get admin rights on its own repo?~~ **Answered:** yes. AEP creates the repo and gives
    TM admin rights; TM sets branch policies and the tag permission. The repo name doesn't matter;
    for the training we create a temporary repo with any name. TM's team leader owns the
    Environments `tm-dev`…`tm-prod` and their approvals.
16. ~~Which team owns the SAP → Solace hop?~~ **Answered:** another team, not in this training.
    Solace is SaaS with vendor support. We assume that hop works; if it doesn't, TM escalates to that
    team or Solace support. It is not TM's problem to fix.

**Confirmed on 2026-12-22:** AEP = Analytics Enablement Platform. AEP administers the Azure DevOps
organization and creates TM's repo. TM used to be part of AEP and is now an independent team.
NL = business acceptance in the Netherlands; UAT and Acc are the same environment. IaC is Terraform.
Whether AEP already uses "Required template" checks on its service connections is unknown; if not,
the training shows how they work (Lab 3 stretch).

**Asks to the Solace owners** (SAP → Parsable leg; background in `v3-architecture-options.md` §0.1):
- Broker version (DMQ behaviour differs before 10.25.10; "Rejected" status codes need 10.12+).
- Max-redelivery on the queues behind TM's RDPs (the default is unlimited).
- Who monitors the DMQ, and how TM sees what lands there.
- Max response wait time (default 30 s) and outgoing connection count (default 3) per RDP.
- Whether `traceparent` can travel in Solace user properties end to end (Day 3 Lab 6).

**Asks to Parsable** (Parsable → SAP leg):
- A webhook contract: retry policy on non-2xx and timeouts, request signing, an idempotency key
  per event, and a revision or version field.
- API rate limits for writing back, and a persistent system-user token for TM (login tokens
  expire after 30 days), kept in Key Vault with a rotation runbook.

Detailed answers to the architecture questions (compute alternatives, what's deployed where,
the ops webapp, New Relic logs, retries/DLQ) are in
[`v3-architecture-options.md`](v3-architecture-options.md).

---

## 7. What changed vs the earlier drafts

The pre-meeting drafts (a generic v2 plan and a first v3 package) were removed from the repo;
they remain in git history.

| Earlier drafts assumed | v3 (this document) |
|---|---|
| Generic "SAP integration platform", Service Bus/Kafka as the messaging answer | Parsable + Solace + SAP. Solace is the broker; Kafka explicitly rejected. Service Bus only via RFC if Solace can't cover TM-internal buffering. |
| GraphQL repo in scope | Dropped (not used). |
| Observability taught from scratch, App Insights-centric | Fix the existing `new_relic_tracer` (one span = log bucket). New Relic as backend of record. Sampling isn't the problem at their volume. |
| CI/CD on GitHub Actions (golden repo D1) | Azure Repos + Azure Pipelines in TM's own repo, Environments/approvals, Tosca gate. |
| Git strategy as a Day 1 lecture | Value stream map of *their* change + Conway/Team Topologies diagnosis + ADRs they write themselves. |
| "Working around subscription limits" as a 30-min tail topic | A dedicated RFC + IaC lab, with AEP invited. |
| Compute choice assumed | Explicit decision workshop (Functions / split Functions / Container Apps / AIS). Databricks is out of scope as a compute option. |
| Checklist success criteria | DORA baseline measured on Day 1 and tracked at 90 days. |

Reused material: `training/reference/` (retry deep dive for Day 3, architecture mapping,
Day 2 exercise draft), `packages/integration-platform` (observability, errors),
`repos/golden-rest-python` (Blueprint/ASGI core, ADR 0001, contract tests), and the
lab-branch mechanics in `docs/07-lab-branches.md` (checkpoint branches for each lab).

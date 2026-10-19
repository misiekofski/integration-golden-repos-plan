# DevOps & Python Architecture Training for Heineken
## "Touchless" DevOps Bootcamp – 3-Day Intensive

**Duration:** 3 business days (bootcamp-style)  
**Format:** 20% Theory / 80% Hands-On  
**Hours:** 9:00–17:00 (8 hours/day) with breaks; ~20 hours hands-on total  
**Delivery:** Two parallel versions (A: simulated; B: real Azure)

---

# VERSION A: Self-Contained (No Azure Subscription)

## 3-Day Compressed Agenda

### **DAY 1: Git Strategy + Python Architecture Foundation**

**09:00–09:30 | Opening & Current State**
- Review Heineken's monorepo, environment branches, cherry-pick workflow
- Pain points: What breaks most often? Release delays?
- Quick poll: Team's appetite for change

**09:30–10:15 | Theory: Trunk-Based Development (vs. cherry-pick)**
- Problem: Long-lived branches diverge; cherry-pick is manual, error-prone
- Solution: Trunk-Based Development with feature flags + short-lived branches
- Comparison: Current state (DTAP + cherry-pick) vs. proposed (main + feature/ + flags)
- Why it works at scale (Google, Netflix examples)

**10:15–10:30 | BREAK**

**10:30–12:00 | Hands-On Lab 1: Git Workflow Simulation**
- Attendees clone a Git repo with 5 pre-made branches (dev, test, acceptance, release, main)
- Scenario: Merge a feature from dev → test → acceptance → release → main
- Practice cherry-pick (old way); then merge with rebase (new way)
- Experience: How conflicts appear; how to resolve safely
- **Deliverable:** Team agrees on new Git strategy document (branching rules, naming conventions)

**12:00–13:00 | LUNCH**

**13:00–14:00 | Theory: Python Architecture for Azure Functions**
- OOP vs. Functional: When to use Blueprint (functional) vs. classes (business logic)
- API Contracts: Pydantic models for validation
- Error Handling: Centralized exception handlers, structured logging
- Anti-patterns: Bloated handlers, implicit dependencies, lost exceptions

**14:00–15:00 | Hands-On Lab 2: Code Refactor**
- Live trainer demo: Refactor a messy 100-line handler into clean blueprint + service layer
- Attendees then refactor a provided example
- Add Pydantic validators, exception handling, JSON logging
- Code review in pairs
- **Deliverable:** Reusable handler template + validation decorators

**15:00–15:15 | BREAK**

**15:15–16:15 | Theory: CI/CD Pipeline Conceptual Model**
- Current state: Rebuild per branch; no immutable artifacts
- Problem: Different code runs in Test vs. Prod; rollback = redeploy old branch
- Solution: Build once → promote artifact through environments
- Pipeline stages: Trigger → Lint/Test → Build → Deploy-Dev → Approve → Deploy-Test → ...

**16:15–17:00 | Hands-On Lab 3: Annotated Pipeline Walkthrough**
- Trainer shows a real (annotated) Azure DevOps YAML pipeline on screen
- Attendees code-review it, spot the key parts: triggers, stages, approvals, artifact versioning
- Q&A: How do we run this in our current repo structure? What changes first?
- **Deliverable:** Checklist of pipeline components to implement

---

### **DAY 2: Pipeline Automation + Release/Rollback Strategy**

**09:00–09:15 | Recap & Agenda**
- Yesterday: Git, Python architecture, pipeline concepts
- Today: Build a working pipeline; design release strategy

**09:15–10:15 | Hands-On Lab 4: YAML Pipeline Build (Simulated)**
- Attendees write a YAML pipeline from scratch (trainer provides skeleton)
- Key sections:
  - `trigger:` (path-scoped for monorepo; only build on changes to `/app/taskmanagement/`)
  - `stages:` (Lint → Test → Build → Deploy-Dev → Approval → Deploy-Test)
  - `variables:` (artifacts, version numbers)
  - `jobs:` (run tests, lint, build ZIP artifact)
- Validation: Team peer-reviews each other's YAML
- **Deliverable:** Templated `func-app.yml` ready to use

**10:15–10:30 | BREAK**

**10:30–11:30 | Hands-On Lab 5: Artifact Versioning & Git Tag Simulation**
- Concept: Immutable artifacts (no rebuild per branch)
- Simulation using Git tags: Each tag = a "released" version
- Attendees:
  - Tag a commit as `v1.0.0-dev`
  - "Promote" the artifact (via Git tag manipulation) to `v1.0.0-test`
  - Practice: Roll back by checking out `v1.0.0-previous`
- Learn: How this prevents "it works on my machine" disasters
- **Deliverable:** Versioning strategy document (semantic versioning for Functions)

**11:30–12:30 | LUNCH**

**12:30–13:30 | Theory: Release Strategy, Hotfix Workflow**
- Calendar-driven releases vs. continuous delivery
- Heineken's constraint: Releases on set schedule
- Hotfix process: Branch from main → test in acceptance → deploy via PR
- Rollback triggers: Who decides? Automatic vs. manual?
- Sign-off gates: Who approves? How do we log it?

**13:30–14:45 | Hands-On Lab 6: Release Runbook Design Workshop**
- Facilitator-led scenario: Design Heineken's release calendar (Q1 2027)
- Team answers:
  - When do we cut releases? (e.g., monthly on Fridays)
  - How long is the acceptance testing window? (e.g., 3 business days)
  - Who approves prod deployment? (Tech lead + Business lead)
  - If prod breaks at 02:00 – what's the hotfix process?
- Consensus: Write release runbook (step-by-step checklist, sign-off form, rollback procedure)
- **Deliverable:** Release Runbook (production-ready checklist)

**14:45–15:00 | BREAK**

**15:00–16:30 | Hands-On Lab 7: Secrets + Rollback Drill**
- Theory: Azure Key Vault vs. hardcoding secrets
- Hands-on: Attendees write a Python function that reads a secret from mock Key Vault
- Simulate a rollback: "Old version needs old secret" – show how version pinning prevents chaos
- Scenario: Credential rotation during a release – trace the flow
- **Deliverable:** Secrets management pattern (code + checklist)

**16:30–17:00 | Day 2 Wrap-Up**
- Pipeline template complete
- Release strategy defined
- Team confident in rollback procedure
- Parking lot for Day 3

---

### **DAY 3: Observability, Integration Patterns & Handoff**

**09:00–09:15 | Recap: Where We Are**
- Day 1: Git + Python architecture
- Day 2: Pipeline + release strategy
- Day 3: Observability, then knowledge transfer

**09:15–10:30 | Hands-On Lab 8: Structured Logging + Application Insights**
- Theory: Structured logs (JSON) for machine parsing
- Demo: Trainer instruments a sample Function with:
  - Correlation IDs (trace requests end-to-end)
  - Structured logging (use json.dumps for events)
  - Custom metrics (business events, not just system metrics)
- Attendees:
  - Add logging decorators to their Day 1 refactored code
  - Capture exceptions with context (what failed, why, what we did)
  - Implement correlation ID propagation
- **Deliverable:** Logging template (decorator + example)

**10:30–10:45 | BREAK**

**10:45–11:45 | Hands-On Lab 9: Service Bus & Dead-Letter Pattern (Quick Intro)**
- Problem: Direct HTTP calls fail; no retries; data loss
- Solution: Use queues for decoupling + resilience
- Theory (15 min): Service Bus queues, poison pills, dead-letter queues
- Hands-on (30 min): Attendees write a producer (enqueue message) + consumer (dequeue, process)
- Simulate poison pill: Send bad message → watch it go to DLQ → process it safely
- **Deliverable:** Producer/consumer code template + DLQ handling script

**11:45–12:45 | LUNCH**

**12:45–14:00 | Hands-On Lab 10: Integration Pattern Reference**
- Quick reference guide: When to use:
  - HTTP (simple, sync)
  - Service Bus Queues (async, fire-and-forget, retries)
  - Service Bus Topics (broadcast to many consumers)
  - Event Grid (serverless event routing)
  - Durable Functions (stateful orchestration)
- Attendees map Heineken's current integrations:
  - Which are candidates for Service Bus? Which stay as HTTP?
  - Identify 2–3 high-value refactoring targets (post-training)
- **Deliverable:** Integration pattern decision matrix

**14:00–14:15 | BREAK**

**14:15–15:30 | Theory + Q&A: Managed Identity + RBAC**
- Problem: Hardcoded connection strings + function keys = security debt
- Solution: Managed Identity (token-based, auto-rotated) + RBAC (least privilege)
- Demo: Function app accesses Key Vault via Managed Identity (no secrets in config)
- Quick hands-on: Define RBAC role assignment in Azure
- **Deliverable:** Managed Identity setup checklist

**15:30–16:30 | Knowledge Transfer & Post-Training Plan**
- Recap all 3 days: What we built, what we learned, what comes next
- Review deliverables checklist:
  - Git strategy document ✓
  - Python handler template ✓
  - YAML pipeline ✓
  - Release runbook ✓
  - Logging template ✓
  - Secrets + RBAC checklist ✓
  - Integration pattern reference ✓
- Post-training tasks (Weeks 1–4):
  - Week 1: Implement Git workflow on team's repo
  - Week 2: Deploy pipeline to Azure DevOps
  - Week 3: Run first feature through new workflow
  - Week 4: Hotfix simulation + refine runbooks
- Async support: Trainer available via email/Slack for 30 days
- Optional checkpoint call (Week 4): 2-hour review + troubleshooting

**16:30–17:00 | Closing**
- Feedback survey
- Certificate of completion
- Recordings & materials link
- Contact for follow-up questions

---

## Version A: 3-Day Deliverables

1. **Git Strategy Document** (1 page: branching model, naming, merge rules)
2. **Python Handler Template** (Blueprint + Pydantic + exception handling)
3. **Azure DevOps YAML Pipeline** (templated, ready to customize)
4. **Release Runbook** (step-by-step, sign-off gates, rollback procedure)
5. **Logging Template** (decorator + JSON logging example)
6. **Secrets & RBAC Checklist** (Managed Identity pattern)
7. **Integration Pattern Decision Matrix** (HTTP vs. queues vs. topics)
8. **Observability Starter Kit** (logging config, sample queries)

---

---

# VERSION B: Hands-On with Azure Subscription

## 3-Day Compressed Agenda

### **DAY 1: Git Setup + Python Code Deploy to Dev**

**09:00–09:30 | Opening & Current State Assessment**
- Review Heineken's actual Azure DevOps repo, resource structure, Function Apps
- Live walkthrough: Current monorepo, environment branches, pipeline status
- Azure environment check: Sandbox + pre-prod subscriptions ready?

**09:30–10:15 | Theory: Trunk-Based Development (Fast)**
- Problem statement: Cherry-pick workflow breaks releases
- Solution: Short-lived feature branches + feature flags + main is always deployable

**10:15–10:45 | HANDS-ON: Local Setup (All Attendees)**
- Clone team's actual Azure DevOps repo
- Configure VS Code: Functions extension, Python linter, formatter
- Set up local.settings.json for Dev environment (trainer provides connection strings)
- Run `func start` on a sample team Function

**10:45–11:00 | BREAK**

**11:00–12:30 | Hands-On Lab 1: Python Code Refactor**
- Trainer live-codes: Refactor one of team's existing handlers into clean Blueprint + service layer
- Add Pydantic validators, centralized error handling, JSON logging
- Attendees pair-program a refactor on a different handler
- Test locally with `func start`
- **Deliverable:** Refactored code on feature branch, ready to commit

**12:30–13:30 | LUNCH**

**13:30–14:30 | Hands-On Lab 2: Deploy to Dev (Real Azure)**
- Create a feature branch in team's repo
- Commit refactored code
- (Trainer or Azure admin) manually trigger build/deploy to Dev Function App (OR use Azure DevOps portal)
- Watch deployment succeed in real-time
- Test the live endpoint; review logs in Application Insights
- **Deliverable:** First working deployment; observability verified

**14:30–15:00 | Hands-On Lab 3: Bicep Infrastructure (Abbreviated)**
- Trainer shows a Bicep template for Function App + Storage + Key Vault
- Attendees review it, modify for their environment (names, tags, SKU)
- Deploy to sandbox: `az deployment group create --template-file func-app.bicep --parameters environment=dev`
- Verify resources appear in Portal

**15:00–15:15 | BREAK**

**15:15–16:15 | Hands-On Lab 4: Secrets + Managed Identity (Real)**
- Create Azure Key Vault in sandbox
- Store a test secret (e.g., `test-api-key=my-secret`)
- Assign Managed Identity to Function App
- Grant Function App access to Key Vault via RBAC
- Write a Python function that retrieves the secret (no hardcoded strings)
- Test in Dev Function App
- **Deliverable:** Secrets management pattern working end-to-end

**16:15–17:00 | Day 1 Wrap-Up**
- Code deployed, logging working, secrets managed via Key Vault
- Day 2 preview: Build the CI/CD pipeline

---

### **DAY 2: CI/CD Pipeline + Release Strategy**

**09:00–09:15 | Recap: Yesterday's Deploy**
- Review: Code → Dev → logs → secrets. All working.
- Today: Automate this via pipeline; design release process

**09:15–10:30 | Hands-On Lab 5: Azure DevOps YAML Pipeline Build**
- Trainer + team collaboratively write the pipeline for team's monorepo
- Key components:
  - `trigger:` (path-scoped to team's function directory)
  - `stages:` (Lint → UnitTest → BuildArtifact → DeployDev → ApprovalGate → DeployTest)
  - `variables:` (artifact versioning, connection strings)
- Attendees alternate as driver/navigator
- **Deliverable:** Working `func-app.yml` in team's repo

**10:30–10:45 | BREAK**

**10:45–11:45 | Hands-On Lab 6: First Pipeline Execution**
- Commit the YAML pipeline to the repo
- Push to `feature/training-day2` branch
- Watch the pipeline trigger automatically (path-scoped)
- Monitor build logs in real-time:
  - Linting step: Passes? Fails? (trainer introduces a deliberate style issue to fix)
  - Unit test step: Run tests against sample code
  - Artifact: ZIP built and versioned
- Team watches deployment to Dev succeed via pipeline (not manual)
- **Deliverable:** Pipeline builds automatically; artifacts versioned

**11:45–12:45 | LUNCH**

**12:45–13:45 | Hands-On Lab 7: Approval Gates + Test Deployment**
- Configure approval gate in Azure DevOps (requires designated approver)
- Attendees request approval to deploy to Test environment
- Trainer approves; pipeline continues
- Code deploys to Test Function App (real resource)
- Team verifies in Application Insights (logs show both Dev + Test traffic)
- **Deliverable:** Multi-stage pipeline working; approval gates enforced

**13:45–14:45 | Theory + Practice: Release Strategy & Hotfix Workflow**
- Design Heineken's release calendar (when, who, gates)
- Hotfix scenario: Break discovered in Test → create hotfix branch → deploy → test → promote
- Hands-on: Team members draft release runbook (sign-off, rollback triggers, comms)
- Walk through one complete hotfix scenario on paper
- **Deliverable:** Release Runbook + sign-off checklist

**14:45–15:00 | BREAK**

**15:00–16:15 | Hands-On Lab 8: Rollback Drill (Real)**
- Scenario: New code in Test is broken; rollback to previous version
- Method 1: Redeploy previous artifact (via pipeline, selecting old version)
- Method 2: Azure Functions Slots (swap back to previous deployment slot)
- Attendees practice both; measure time to rollback (<5 minutes)
- Verify Application Insights shows traffic shift
- **Deliverable:** Rollback procedure validated; MTTR documented

**16:15–17:00 | Day 2 Wrap-Up**
- Pipeline automated; multi-stage deployments working
- Release strategy defined; rollback practiced
- Tomorrow: Observability, integration patterns, handoff

---

### **DAY 3: Observability, Resilience Patterns & Handoff**

**09:00–09:15 | Recap: Pipeline Working**
- Yesterday: YAML pipeline → automatic deployments to Dev/Test
- Today: Add observability & messaging patterns; then knowledge transfer

**09:15–10:30 | Hands-On Lab 9: Application Insights Deep-Dive**
- Instrument refactored code from Day 1 with correlation IDs + custom metrics
- Attendees write queries to:
  - Show end-to-end request latency
  - Identify slow downstream calls
  - Alert on error rate spike
- Set up an alert rule: "If error count > 10 in 5 min, email on-call"
- Test: Manually invoke endpoint with errors; watch alert fire
- **Deliverable:** Observability dashboard + alert rules live

**10:30–10:45 | BREAK**

**10:45–11:30 | Hands-On Lab 10: Service Bus Producer/Consumer**
- Create a Service Bus queue in sandbox
- Write a Function that produces messages (enqueue)
- Write a Function that consumes messages (dequeue, process)
- Deploy both to Dev via pipeline
- End-to-end test: Message flows through queue; logs show processing
- **Deliverable:** Working message handling pattern

**11:30–12:15 | Hands-On Lab 11: Dead-Letter Queue Handling**
- Send a poison pill (malformed message) to the queue
- Consumer rejects it → message goes to DLQ
- Write a DLQ handler Function: inspects, logs, alerts
- Deploy DLQ handler; test
- **Deliverable:** DLQ handling pattern + alerting

**12:15–13:15 | LUNCH**

**13:15–14:00 | Quick Hands-On: Cosmos DB Integration (If Applicable)**
- If team uses Cosmos DB: Rapid lab
- Write a Function that writes to Cosmos DB (batches)
- Handle rate-limiting (429 errors) with exponential backoff
- Test: Rapid writes, observe backoff in logs
- **Deliverable:** Cosmos DB pattern + error handling

**14:00–14:30 | Theory: Integration Pattern Reference (Fast)**
- Decision matrix: HTTP vs. Queue vs. Topic vs. Event Grid
- When to use Durable Functions
- Idempotency patterns (prevent double-processing)
- Map team's current integration points to patterns

**14:30–15:00 | BREAK**

**15:00–16:00 | Knowledge Transfer Workshop**
- Review all 3-day deliverables:
  - Git strategy ✓
  - Python handler template ✓
  - YAML pipeline (live in Azure DevOps) ✓
  - Release runbook ✓
  - Secrets + RBAC (implemented) ✓
  - Observability (Application Insights) ✓
  - Service Bus pattern ✓
  - DLQ handling ✓
- Post-training roadmap:
  - Week 1: Finalize Git workflow; all code uses new patterns
  - Week 2: Run first feature end-to-end (commit → pipeline → deploy → monitor)
  - Week 3: Hotfix scenario (simulate or real); validate runbook
  - Week 4: Acceptance + Production deployment via pipeline
- 30-day async support (email/Slack)
- Optional checkpoint call (Week 4)

**16:00–17:00 | Closing + Q&A**
- Open Q&A: Any blocking questions?
- Feedback survey
- Certificate of completion
- Materials archive (GitHub or Azure DevOps Wiki)
- Trainer contact info for follow-up

---

## Version B: 3-Day Deliverables (All Live, Real Azure)

1. **Git workflow implemented** (branches, naming, team agreement)
2. **Python handler template** (Blueprint + validation + logging)
3. **Azure DevOps YAML pipeline** (live, path-scoped, multi-stage)
4. **Release runbook** (sign-off, rollback, hotfix procedures)
5. **Secrets management** (Key Vault + Managed Identity, working)
6. **Application Insights dashboard** (logs, metrics, alerts configured)
7. **Service Bus pattern** (producer/consumer, DLQ handling)
8. **Observability starter kit** (KQL queries, alert rules)
9. **Bicep infrastructure templates** (Function App, Storage, Key Vault)

---

---

# Comparison: Version A vs. Version B (3-Day)

| Aspect | Version A | Version B |
|--------|-----------|----------|
| **Prerequisites** | Git, VS Code, Python | + Azure subscription access |
| **Infrastructure** | Simulated, local, Git-based | Real Azure (Dev/Test/Prod) |
| **Hands-On Labs** | 10 labs (Git, code, YAML review, design) | 11 labs (actual deployments, pipelines live) |
| **Cost** | €7,000–9,000 | €12,000–16,000 + Azure usage (~€150–300) |
| **Confidence Post-Training** | Moderate (theory validated, ready to implement) | High (patterns proven on real resources) |
| **Time to First Deployment** | 1–2 weeks (setup overhead) | Immediate (resources already live) |
| **Ideal For** | Pre-training, policy constraints, offline prep | Teams ready to deploy; maximum hands-on |

---

# Pricing: 3-Day Intensive

## Version A: Self-Contained
- **5 contact days → compressed to 3:** €7,000–9,000 (all-inclusive)
- Includes: Materials, recordings, Git templates, YAML pipeline template, release runbooks
- 1 month async support (email/Slack)
- Optional checkpoint call (Week 4): +€1,000

## Version B: Hands-On with Azure
- **5 contact days → compressed to 3:** €12,000–16,000 (all-inclusive)
- Includes: All Version A materials PLUS real deployments, infrastructure setup, troubleshooting
- Azure resource usage: Team covers (~€150–300 for 3 days)
- 1 month async support + hands-on troubleshooting
- Optional checkpoint call (Week 4): +€1,500 (architect review)

---

# Pre-Training Requirements (3-Day Intensive)

## For Both Versions
- [ ] Python 3.10+, Git, VS Code installed on attendee machines
- [ ] Familiarity with Pydantic (attendees read 30-min intro guide)
- [ ] Azure Functions fundamentals (skim Azure docs, 20 min)
- [ ] Attendee: Review team's current repo structure (30 min)

## For Version B Only (Add)
- [ ] Azure DevOps access confirmed (repo + pipeline permissions)
- [ ] Sandbox subscription access granted (all attendees)
- [ ] Pre-prod subscription (read access, trainer handles deployment permissions)
- [ ] Coordination with Azure admin: Confirm Key Vault, Service Bus available
- [ ] Pre-work (1 hour): Team provides sample Function code for refactoring

---

# Next Steps

1. **Which version?** A (simulated) or B (hands-on Azure)?
2. **Preferred dates?** 3 consecutive business days or spread over 2 weeks?
3. **Attendee list?** Names, roles, current experience level
4. **Azure coordination (Version B)?** Confirm subscription access; provide connection details
5. **Async support?** 30-day window; optional Week 4 checkpoint call?

**Ready to schedule. What questions?**

---

## Appendix: Sample 3-Day Timeline

**Monday 09:00–17:00 (Day 1)**
- Git strategy + Python architecture foundation
- First hands-on labs
- Deliverable: Git strategy doc + Python template

**Tuesday 09:00–17:00 (Day 2)**
- Pipeline automation + release strategy
- Multi-stage deployment practice
- Deliverable: YAML pipeline live (Version B) or templated (Version A)

**Wednesday 09:00–17:00 (Day 3)**
- Observability + integration patterns
- Knowledge transfer + post-training roadmap
- Deliverable: Observability dashboard + runbooks complete

---

**End of 3-Day Training Proposal**

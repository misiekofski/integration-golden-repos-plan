# DevOps & Python Architecture Training for Heineken
## "Touchless" DevOps Bootcamp – Two Delivery Versions

**Prepared for:** Heineken Integration Platform Team  
**Date:** October 2026  
**Duration:** 4-5 days (bootcamp-style)  
**Format:** 20% Theory / 80% Hands-On Coding  
**Delivered by:** Azure Serverless Python Specialist

---

## Executive Overview

This training bridges the gap between Heineken's team of strong Python developers and the DevOps practices required for production-ready, automated serverless deployments on Azure. We deliver two parallel versions to accommodate infrastructure access constraints:

- **Version A:** *Self-Contained* – No Azure subscription required; uses local simulation, theory, and code-in-git scenarios
- **Version B:** *Hands-On on Azure* – Full sandbox + pre-prod subscription access; real resource provisioning and deployment

Both versions arrive at the same production-ready skeleton and standards.

---

## Scope & Constraints

### What We Prioritize ✓
- Source control workflows (Trunk-Based Development + feature branching)
- Automated build, test, and deploy pipelines
- Environment promotion with quality gates
- Secrets management and Managed Identity patterns
- Python code architecture (OOP vs. Functional; API contracts; validation)
- Observability basics (structured logging, Application Insights)
- Rollback strategy and deployment safety

### What We Explicitly Limit ✗
- Advanced Databricks-specific tuning (treated as a consumer of Function outputs)
- Enterprise-scale cost optimization
- Multi-tenant SaaS patterns
- Real-time machine learning model serving
- Full API Management gateway design (covered at conceptual level only)

---

# VERSION A: Self-Contained (No Azure Subscription Required)

## Target Delivery Scenario
- Team with constrained Azure access or preference for offline/simulated labs
- Pre-training preparation before live Azure access is granted
- Ideal for remote or asynchronous onboarding
- Incorporates recordings, live-coded demos, and local CLI tooling

## High-Level Agenda

### Day 1: Git, Source Control & Release Workflows

**Morning (Theory + Guided Practice)**
- Current state assessment: cherry-pick vs. automated promotion
- Trunk-Based Development vs. GitFlow – trade-offs
- Feature flags for safe rollout without branching complexity
- Interactive: Simulate a 3-environment release cycle using Git-only (no CI yet)

**Afternoon (Hands-On Lab)**
- Local Git workflow lab: Create 5 branches, simulate promotion via rebase + merge
- Script-based automation: Write a Python script that auto-generates release notes from commit messages
- Practice hotfix workflow: Branch from main, cherry-pick back to dev/test/acceptance
- **Deliverable:** Team commits to a Git strategy document (e.g., Trunk-Based with feature flags)

---

### Day 2: Python Code Architecture & API Design

**Morning (Live-Coded Lectures + Code Review)**

**Part 1: OOP vs. Functional in Azure Functions**
- When to use Blueprint patterns (functional, stateless)
- When to introduce domain classes (validation, business logic)
- Anti-pattern: Bloated class hierarchies; Better pattern: Small, single-responsibility decorators
- Live demo: Refactor a 3-layer monolithic handler into clean Blueprint + Services

**Part 2: API Contracts & Unified Error Handling**
- Pydantic models for request/response validation
- Centralized exception handlers using Blueprint middleware
- HTTP status code conventions (4xx for client; 5xx for server errors)
- Structured logging (JSON format) – what to log and when

**Afternoon (Pair Programming Lab)**
- Attendees code a sample Azure Function endpoint:
  - Accepts JSON payload (validated by Pydantic)
  - Calls a mock external service (simulates failure cases)
  - Returns consistent response format with correlation ID
  - Logs all events in structured JSON
- Lab includes deliberate bugs: invalid input, timeouts, partial failures – team fixes them
- **Deliverable:** A reusable blueprint template + exception handling decorator library

---

### Day 3: CI/CD Pipelines & Deployment Automation

**Morning (Conceptual Deep-Dive + Walkthrough)**

**Part 1: Pipeline Anatomy**
- Stages: Trigger → Compile/Lint → Test → Build Artifact → Deploy-Dev → Quality Gate → Deploy-Prod
- What artifacts are (immutable, versioned packages vs. rebuilding from source)
- Environment promotion gates: approval, automated validation, rollback triggers
- Comparison: Current rebuild-per-branch vs. proposed build-once-promote-many

**Part 2: YAML Pipeline Design**
- Template-based pipelines (vs. GUI configuration)
- Path-scoped triggers (monorepo patterns)
- Secret injection via Key Vault or variable groups
- Conditional stages (only deploy to prod on tag / manual approval)

**Interactive Demo:** Live walkthrough of an annotated Azure DevOps YAML pipeline (slides + recorded scenario)

**Afternoon (Simulation Lab)**
- Using `azure-devops-cli` and a local Git repo, simulate a multi-environment pipeline
- Attendees configure trigger conditions, approval gates, and artifact versioning (in YAML)
- Practice: Promote a "release" from dev → test → acceptance via Git tags (simulating artifact versions)
- Simulate a rollback scenario: Revert a release and trigger a re-deployment
- **Deliverable:** A templated `func-app.yml` ready to port to their Azure DevOps project

---

### Day 4: Release Strategy, Versioning & Secrets Management

**Morning (Workshop Style)**

**Part 1: Release Patterns & Risk Mitigation**
- Calendar-driven releases vs. continuous delivery
- Versioning strategies: Semantic Versioning vs. timestamp-based
- Canary deployments, blue-green, and feature flags
- Rollback planning: When to rollback vs. hot-fix forward
- Release checklists and sign-off workflows

**Part 2: Secrets Management & Managed Identity**
- Function app keys (old way) vs. Managed Identity (new way)
- Azure Key Vault references in configuration
- Least-privilege service principal design
- Rotation policies and break-glass procedures

**Afternoon (Hands-On Lab)**

**Secrets Lab:**
- Create a local Python Azure Function that retrieves a secret from a mock Key Vault
- Implement Managed Identity authentication pattern (token fetch, API call)
- Lab scenario: Rotate a credential mid-deployment – trace how it propagates
- Test fallback/retry logic when Key Vault is unreachable

**Release Strategy Workshop:**
- Team designs a release calendar for Q1 (fictitious but realistic scenario)
- Map feature backlogs to release windows
- Plan a hotfix workflow for a production issue
- Define who approves releases and at what gates
- **Deliverable:** Release strategy document + sign-off checklist

---

### Day 5: Integration Patterns & Observability (Optional, or Shorter Session)

**Morning (Conceptual + Guided Practice)**

**Part 1: Service Bus & Event Grid Patterns**
- When to use queues vs. topics vs. Event Grid subscriptions
- Dead-letter queue handling and retry logic
- Poison pill detection and exponential backoff
- Message ordering guarantees

**Part 2: Observability for Serverless**
- Structured logging in Python (structured-log library or built-in JSON)
- Application Insights integration (instrumentation key injection)
- Custom metrics and events
- Distributed tracing: correlation IDs across Function → Event Hub → downstream service
- Alert policy design (avoid false positives)

**Afternoon (Lab)**
- Implement a Function that sends messages to a mock Service Bus queue
- Add correlation ID to all log entries
- Simulate a poison pill scenario; trigger dead-letter handling
- Configure Application Insights dashboard with custom queries
- **Deliverable:** Observability template (logging config, dashboard queries, alert rules)

---

## Version A Deliverables

1. **Git Strategy Document** – Chosen branching model, naming conventions, cherry-pick vs. merge rules
2. **Python Code Templates** – Blueprint structure, Pydantic validators, exception handlers, logging decorators
3. **Azure DevOps YAML Template** – Ready-to-customize pipeline with path scoping, approval gates, versioning
4. **Release Strategy Document** – Calendar, versioning, sign-off gates, hotfix procedure
5. **Secrets Management Pattern** – Code example (Managed Identity, Key Vault references)
6. **Observability Starter Kit** – Logging config, Application Insights dashboard queries, sample alert rules
7. **Team Playbooks** – Deployment runbook, rollback procedure, on-call troubleshooting checklist

---

## Version A Labs & Hands-On Sessions Summary

| Lab | Day | Duration | Outcome |
|-----|-----|----------|---------|
| Git Release Workflow | 1 | 2h | Commits to branching strategy |
| Python API Blueprint | 2 | 3h | Reusable handler + validation template |
| Pipeline YAML Simulation | 3 | 3h | Templated `func-app.yml` |
| Secrets & Managed Identity | 4 | 2h | Pattern for local dev + cloud |
| Service Bus & Observability | 5 | 3h | Working examples in repo |

**Total Hands-On Hours:** ~13 hours over 5 days (aligns with 80% hands-on goal)

---

---

# VERSION B: Hands-On with Azure Subscription Access

## Target Delivery Scenario
- Team with Azure sandbox + pre-prod subscription access
- Preference for real resource provisioning, deployment, and failure scenarios
- Building actual infrastructure and deploying real code
- Immediate application of patterns to team's production environment

## High-Level Agenda

### Day 1: Source Control, Azure Setup & Local Development Environment

**Morning (Theory + Hands-On Setup)**
- Current state walkthrough of team's monorepo and environment branches
- Design new Trunk-Based Development workflow
- Setup: Clone team's Azure DevOps repo, configure VS Code + Azure Functions Core Tools
- Discuss: How to preserve existing environment-specific configs during transition

**Hands-On Activities:**
- Each attendee clones the repo, sets up local.settings.json for Dev/Test environments
- Create a feature branch following new conventions
- Explore the existing Function structure (blueprint vs. class-based)
- Mock a local invocation of a team Function (no cloud calls yet)

**Afternoon (Infrastructure as Code Setup)**
- Introduction to Bicep for Infrastructure-as-Code
- Audit team's current Azure resources (manual Portal configuration)
- Hands-on: Define a simple Azure Function App + Storage Account in Bicep
- Deploy to sandbox subscription, verify resources appear in Portal
- Discuss: Immutable infrastructure patterns and configuration drift

**Deliverable:** Working Bicep templates for Function App, Storage, and Key Vault (team's core resources)

---

### Day 2: Python Architecture & Deploy to Dev Environment

**Morning (Live Coding Workshop)**

**Part 1: Blueprint & Class-Based Architecture**
- Live refactoring: Take team's existing monolithic handler → Blueprint-based service layer
- Pydantic models, validation, and error contracts
- Dependency injection pattern for testing and flexibility
- Decorators for logging, authentication, and error handling

**Part 2: Observability Integration**
- Deploy code with Application Insights instrumentation
- Configure structured JSON logging
- Watch logs stream in real-time from the cloud

**Afternoon (Deploy to Dev)**
- Attendees commit their refactored code to feature branch
- Manually trigger deployment to Dev Function App (via portal or CLI)
- Test the live endpoint, review logs in Application Insights
- Simulate a failure: Missing environment variable, malformed input – trace logs
- Rollback to previous version using Azure Portal

**Deliverable:** First production-like Python code deployed to Dev; end-to-end logging setup verified

---

### Day 3: CI/CD Pipeline Automation & Environment Promotion

**Morning (Design Workshop)**

**Part 1: Design the Pipeline Architecture**
- Map team's promotion flow: feature → dev → test → acceptance → release → main (prod)
- Determine quality gates at each stage (unit tests, integration tests, approval)
- Discuss: Immutable artifacts vs. rebuild per branch (justify the change)
- Build a YAML pipeline template collaboratively

**Part 2: Secrets & Access Control**
- Create Azure Key Vault for secrets
- Grant Function App Managed Identity least-privilege RBAC
- Store connection strings, API keys, credentials in Key Vault
- Observe how secrets are injected at runtime (no hardcoding)

**Afternoon (Build & Deploy Pipeline)**
- Configure Azure DevOps Repository for path-scoped triggers
- Create a YAML pipeline that:
  - Triggers on push to `feature/*` branches
  - Runs linting (pylint/flake8) and unit tests
  - Builds a versioned artifact (ZIP file with timestamp or semver)
  - Deploys to Dev automatically
  - Requires approval to promote to Test
- Team watches their first automated deployment happen
- Intentionally break the build; watch it fail and fix it

**Deliverable:** End-to-end CI/CD pipeline (`func-app.yml`) deployed to team's Azure DevOps project

---

### Day 4: Release Strategy, Rollback & Production Deployment

**Morning (Scenario-Driven Workshop)**

**Part 1: Release Patterns**
- Design the release calendar for next quarter
- Implement feature flags for safe, decoupled rollout
- Plan a hotfix scenario: Break discovered in Acceptance – how do we fix, test, and release?

**Part 2: Deployment Safety & Monitoring**
- Blue-green deployment strategy using Function App slots
- Swap slots to route traffic to new version
- Monitor Application Insights metrics during swap
- Auto-rollback if error rate spikes

**Afternoon (Hands-On: Staged Rollout)**
- Create a "problematic" release: Introduce a latency bug
- Deploy to Test via the pipeline
- Observe failures in Application Insights
- Implement a rollback: Swap back to previous slot
- Deploy a fix, re-test, promote to Acceptance

**Additional Scenario: Hotfix in Prod**
- Simulate a production issue: Data corruption in Cosmos DB writes
- Branch a hotfix from main
- Fast-track through Acceptance with abbreviated testing
- Deploy to Prod via PR merge
- Monitor for regressions
- Cherry-pick hotfix back to development/test/acceptance (ensure no divergence)

**Deliverable:** Documented release runbook, rollback procedures, and Acceptance sign-off checklist

---

### Day 5: Integration Patterns, Resilience & Ongoing Operations

**Morning (Patterns Workshop)**

**Part 1: Service Bus & Event-Driven Architecture**
- Assess team's current integration points (manual HTTP calls, direct DB queries)
- Design Service Bus queue/topic topology for decoupling
- Implement message producers and consumers using Azure Functions

**Part 2: Reliability & Resilience**
- Idempotency patterns: Ensure messages processed exactly-once despite retries
- Dead-letter queue handling: Consume from DLQ, log, alert, manual intervention
- Exponential backoff and circuit breaker patterns
- Testing failure scenarios (simulated outages, timeouts)

**Afternoon (Hands-On Lab: Resilience)**
- Deploy a Function pair: Producer → Service Bus Queue → Consumer
- Add message deduplication (idempotency key in message headers)
- Implement poison pill detection: Send malformed messages, watch DLQ fill
- Process dead-lettered messages: Inspect, fix, re-queue
- Configure alerting: Alert on DLQ message count threshold
- Simulate a downstream failure; observe automatic retries and eventual DLQ placement

**Optional: Cosmos DB Integration**
- If Cosmos DB is in scope: Deploy a Function that writes to Cosmos DB
- Implement partition key selection and bulk insert patterns
- Handle rate limiting and exponential backoff
- Test failure recovery: Cosmos DB temporarily unavailable → Function retries → succeeds

**Deliverable:** Production-ready message handling patterns, DLQ processing script, alert rules

---

### Day 5 Alternative: Infrastructure as Code & GitOps (If Messaging Not Needed)

**Morning (IaC Deep Dive)**
- Refine Bicep templates to include all team resources: Functions, Storage, Cosmos DB, Key Vault, Application Insights, Service Bus
- Add parameters for environment-specific configs (Dev has 1 instance; Prod has 3 with auto-scale)
- Implement tagged versioning of Bicep templates

**Afternoon (GitOps Workflow)**
- Commit Bicep templates to Git
- Configure the pipeline to validate and deploy Bicep on commit
- Destroy and recreate Test environment via Bicep deployment (prove immutability)
- Simulate a drift scenario: Manual Portal change → detect drift → reconcile with Git

**Deliverable:** Production Bicep templates in Git, GitOps deployment pipeline

---

## Version B Deliverables

1. **Bicep Infrastructure Templates** – Function App, Storage, Key Vault, Cosmos DB, App Insights, Service Bus
2. **Azure DevOps YAML Pipeline** – Path-scoped, multi-stage, approval gates, versioned artifacts
3. **Python Code Baseline** – Blueprint-based Function handlers, Pydantic models, logging decorators
4. **Secrets & RBAC Config** – Key Vault setup, Managed Identity, least-privilege roles
5. **Release Runbook** – Step-by-step production deployment, rollback procedure, sign-off gates
6. **Resilience & Integration Patterns** – Service Bus producers/consumers, DLQ handling, idempotency
7. **Observability Dashboard** – Application Insights queries, alert rules, custom metrics
8. **Team Playbooks** – On-call runbook, rollback decision tree, hotfix procedure
9. **Deployment Audit Trail** – All releases tracked in Git + Application Insights for compliance

---

## Version B Labs & Hands-On Sessions Summary

| Lab | Day | Duration | Outcome |
|-----|-----|----------|---------|
| Local Setup & Bicep Templates | 1 | 3h | IaC for team's core resources |
| Python Code Refactor & Deploy | 2 | 3h | Code deployed to Dev; logging verified |
| CI/CD Pipeline Build | 3 | 4h | End-to-end pipeline in Azure DevOps |
| Release & Rollback Scenarios | 4 | 4h | Release runbook + rollback procedures |
| Service Bus Resilience | 5 | 3h | Message handling, DLQ, alerting (OR IaC & GitOps) |

**Total Hands-On Hours:** ~17 hours over 5 days (exceeds 80% hands-on goal)

---

---

# Comparison: Version A vs. Version B

| Aspect | Version A | Version B |
|--------|-----------|----------|
| **Prerequisites** | Git, VS Code, Python 3.10+ | + Azure subscription (sandbox + pre-prod) |
| **Infrastructure** | Local simulation, recorded demos | Real Azure resources provisioned |
| **Deployment Practice** | Simulated via Git tags and YAML review | Real deployments to Dev/Test/Prod |
| **Cost** | None | ~$50–200 (sandbox usage for 5 days) |
| **Ideal For** | Pre-training, offline access, policy constraints | Teams ready to build immediately, full hands-on |
| **Time to Production** | 1–2 weeks post-training (setup overhead) | 2–3 days (resources already live) |
| **Failure Scenarios** | Discussed, code-reviewed | Experienced live (Service Bus timeouts, quota limits, etc.) |
| **Team Confidence** | Moderate (theory validated) | High (patterns proven on real resources) |

---

# Training Mechanics & Delivery Model

## Facilitation Style
- **Pair Programming:** Trainer codes live while attendees follow; frequent role-swap (trainer → observer, attendee → driver)
- **Deliberate Mistakes:** Trainer introduces bugs intentionally to teach debugging and troubleshooting
- **Group Problem-Solving:** Challenges posed; team debates solutions before trainer reveals answer
- **Code Walkthroughs:** Existing team code reviewed; refactored live with team input

## Pacing & Flexibility
- **Adjustments on the fly:** If team is unfamiliar with Pydantic, extend Day 2 morning; compress Day 5 lab
- **Deep-Dives:** If release strategy is contentious, dedicate extra time; defer some labs to post-training workshops
- **Async Materials:** All demos recorded for reference; code templates and playbooks available in Git for post-training review

## Prerequisites & Pre-Work
- Attendees should have Python 3.10+, VS Code, and Git installed locally
- **Pre-work (1–2 hours):**
  - Review the team's current Azure DevOps repository structure
  - Skim the Azure Functions documentation (blueprints section)
  - Familiarize with Pydantic and dataclass patterns
  - (Version B only) Verify Azure subscription sandbox access is granted

---

# Success Metrics & Post-Training Support

## By End of Training, Team Should Demonstrate:
1. ✓ Merge a feature through a complete Git → Dev → Test → Acceptance workflow without cherry-picks
2. ✓ Deploy a Python Function with validated input, structured logging, and error handling
3. ✓ Trigger a CI/CD pipeline that automatically lints, tests, and deploys code
4. ✓ Execute a rollback scenario in <10 minutes
5. ✓ Explain when to use Service Bus queues vs. direct HTTP calls
6. ✓ Configure Application Insights alerts and interpret logs

## 30-Day Post-Training Checkpoint
- **Week 1:** First feature merged via new Git workflow; CI/CD pipeline handling day-to-day commits
- **Week 2:** Release to Test environment via pipeline; team observes automated quality gates
- **Week 3:** Hotfix scenario executed (simulated or real); rollback procedures validated
- **Week 4:** Knowledge transfer embedded; new team members onboarded using playbooks

## Post-Training Support Included
- **1 month of async support:** Email/Slack for clarifications, troubleshooting pipeline issues
- **Optional 2-hour checkpoint session (Week 4):** Review progress, address gaps, refine runbooks
- **Recorded session archive:** All demos, code walkthroughs, and labs available for replay

---

# Pricing & Engagement

## Version A: Self-Contained (No Infrastructure)
- **Duration:** 5 days (30 contact hours)
- **Delivery:** Remote (live + recorded)
- **Cost:** €12,000–15,000 (all-inclusive: facilitation, materials, recordings, 1-month support)
- **Setup:** Trainer provides pre-built labs, code stubs, simulated CI/CD environment

## Version B: Hands-On with Azure
- **Duration:** 5 days (35+ contact hours, including real deployment delays)
- **Delivery:** Remote (live, real-time Azure deployments)
- **Cost:** €18,000–22,000 (includes Version B infrastructure + troubleshooting, plus all Version A materials)
- **Azure Costs:** Team covers sandbox/pre-prod resource usage (~€100–300 for week)
- **Setup:** Trainer coordinates with team's Azure admin for subscription access; validates pipeline beforehand

## Optional Add-Ons
- **Extended Release Workshops (1–2 days):** Deep-dive into calendar, approval workflows, stakeholder comms (~€3,000–5,000)
- **Databricks Integration Bootcamp (2 days):** If Cosmos DB → Databricks pipeline is in scope (~€6,000–8,000)
- **Follow-Up Architecture Review (1 day):** 4–6 weeks post-training; audit team's implemented patterns (~€3,000)

---

# Trainer Profile & Qualifications

**Required Experience:**
- 8+ years Python development, 4+ years Azure serverless
- Deep hands-on experience with Azure Functions, Service Bus, Application Insights, DevOps Pipelines
- Track record of greenfield serverless migrations
- Comfortable with both Windows/VS Code and command-line Azure CLI
- Experience teaching engineers (not just presenting)

**Nice-to-Have:**
- Prior work with Databricks and Cosmos DB
- SAP integration background
- Experience with large enterprises and compliance workflows

---

# Next Steps & Engagement

1. **Confirm Training Version:** Does Heineken prefer Version A (self-contained) or Version B (hands-on Azure)?
2. **Identify Attendees:** Which team members? Roles? Current Azure/Python experience?
3. **Gather Existing Code:** Share sample Function code, current pipeline YAML, Azure resource structure
4. **Scheduling:** Preferred dates and time zone? Back-to-back 5 days or spread over 2–3 weeks?
5. **Azure Access (Version B Only):** Confirm sandbox + pre-prod subscription access; coordinate with Azure admin
6. **Logistics:** Virtual or on-site? Meeting links, recording permissions, collaboration tools (Azure DevOps, Teams, etc.)

---

## Appendix: Sample Agenda (Day 1, Version B as Example)

### **Day 1: Source Control & Local Development Setup**

**09:00–09:30 | Opening & Current State Assessment**
- Trainer reviews Heineken's monorepo structure, environment branches, cherry-pick workflow
- Team shares pain points: What's hardest about current promotion process?

**09:30–10:30 | Theory: Trunk-Based Development vs. GitFlow**
- Whiteboard: Draw both models; discuss trade-offs
- Real-world example: How Netflix/Google do it (minimal long-lived branches, feature flags)
- Q&A: Will our release calendar still work? (Yes, with feature flags)

**10:30–11:00 | BREAK**

**11:00–12:30 | Hands-On: Local Repo Setup**
- Attendees clone team's Azure DevOps repo (Trainer provides credentials if needed)
- Configure VS Code: Azure Functions extension, Python linter (pylint), formatter (black)
- Set up local.settings.json for Development environment
- Run `func start` and invoke a sample Function locally

**12:30–13:30 | LUNCH**

**13:30–14:30 | Hands-On: Create Feature Branch & Local Changes**
- Each attendee creates a branch: `{firstName}/{feature}/learning-day-1`
- Make a small change to an existing Function (e.g., add a log statement, tweak a response)
- Test locally with `func start`, verify logs

**14:30–15:30 | Live Demo: Bicep & Infrastructure as Code**
- Trainer demonstrates a Bicep template for a simple Function App + Storage Account
- Walkthrough: Parameters (environment, location), variables, outputs
- Deploy to sandbox: `az deployment group create ...`
- Watch resources appear in Azure Portal

**15:30–16:00 | Attendees: First Bicep Deploy**
- Attendees modify trainer's template (change storage account name, add tagging)
- Deploy to their own sandbox resource group
- Verify in Portal

**16:00–16:30 | Wrap-Up & Day 2 Preview**
- Recap: Git workflow decided, local dev environment working, IaC concepts understood
- Next: Python architecture & Application Insights integration
- Parking lot: Any questions for async follow-up?

**Daily Deliverable:** Feature branch pushed; Bicep templates deployed; local Functions run successfully

---

**End of Training Proposal**

# Heineken DevOps Training Package v3
## "Touchless" DevOps Bootcamp for Azure Serverless Python Development

**Training Focus:** Transform Heineken's team from manual DevOps processes to fully automated, production-ready deployment pipeline.

**Duration:** 3 business days (original 5-day version also included for reference)

---

## 📋 File Structure

### Core Curriculum Files

1. **01-curriculum-3days-revised.md** ⭐ **START HERE**
   - **3-Day intensive curriculum aligned to all 6 learning objectives**
   - Includes detailed Day 1, Day 2, Day 3 agendas
   - Each day broken into morning/afternoon sessions
   - All 12 hands-on labs with deliverables mapped to learning objectives
   - 20 concrete deliverables by end of training
   - Both Version A (self-contained) and Version B (hands-on Azure) covered

2. **02-pre-training-discovery-guide.md**
   - **Trainer's preparation guide for 2–4 weeks before training**
   - Discovery questionnaire to send to client (gathers current state without direct access)
   - 4 contingency scenarios (NDA/no code access, no pipeline, mixed skill levels, limited Azure access)
   - Generic lab templates (sample Function, YAML pipeline) for fallback use
   - Pre-work assignments for attendees
   - Trainer's pre-training checklist

3. **03-curriculum-3days.md**
   - Condensed 3-day curriculum (less detailed than revised version)
   - Quick reference format
   - Same outcomes, less prose

4. **00-curriculum-5days-original.md**
   - Original 5-day comprehensive training
   - Reference material for deeper content on optional topics
   - Databricks integration, advanced patterns

---

## 🎯 Learning Objectives Covered

All **6 required learning objectives** are explicitly mapped across the 3 days:

| # | Objective | Day | Priority |
|---|-----------|-----|----------|
| 1 | Standardize Collaboration (Git) | 1 | 🔴 |
| 2 | Azure Architecture & Messaging | 3 | 🔴 |
| 3 | DevOps Practices vs Current Model | 2 | 🟠 |
| 4 | Release Strategy | 2 | 🟠 |
| 5 | Automate Deployments (CI/CD) | 2–3 | 🟠 |
| 6 | Python Code Architecture & API Contracts | 1 | 🟡 |

---

## 📦 What's Included

### Per-Day Content

**Day 1:** Git Collaboration + Python Architecture
- Git workflow theory + 2 hands-on labs
- Python code architecture (OOP vs Functional)
- Pydantic validation, exception handling, logging
- Deliverables: Git strategy, Python templates, logging decorator

**Day 2:** DevOps + CI/CD + Release Strategy
- Gap analysis (current vs. proposed)
- YAML pipeline design + build
- Release patterns, rollback scenarios
- Deliverables: Pipeline YAML, release runbook, hotfix checklist

**Day 3:** Azure Messaging + Observability + Integration
- Service Bus, Event Grid, Durable Functions
- Retry strategies, dead-letter queue handling
- Structured logging, Application Insights
- Integration pattern decision matrix
- Deliverables: Messaging patterns, observability config, alert rules

---

## 🚀 Two Training Versions

### Version A: Self-Contained (No Azure Subscription)
- Cost: €7,000–9,000
- Labs use local Git repos, simulated deployments
- Generic but realistic sample code
- Trainer provides YAML templates, scripts
- Outcome: Same 20 deliverables; team ready to implement after training
- Timeline: 1–2 weeks post-training to full automation

### Version B: Hands-On with Azure
- Cost: €12,000–16,000 + €150–300 Azure resources
- Labs use real Azure Function Apps, DevOps Pipelines
- Real deployments, failures, rollbacks
- Trainer coordinates with Azure admin for access
- Outcome: 20 deliverables + live infrastructure + confidence
- Timeline: 2–3 days post-training to full automation

---

## 📋 Pre-Training Process (2–4 Weeks Before)

**Use 02-pre-training-discovery-guide.md**

1. **Week 1–2: Discovery**
   - Send discovery questionnaire (15 min for client)
   - Schedule 1-hour pre-training call
   - Understand current state, pain points, team experience

2. **Week 2–3: Preparation**
   - Prepare generic labs (fallback; work standalone)
   - If code shared: Customize labs to their structure
   - Record demo videos
   - Create personalized scenarios

3. **Week 3: Finalization**
   - Review questionnaire responses
   - Customize YAML pipeline to their repo structure
   - Prepare trainer materials
   - Test all labs locally

4. **1 Week Before: Attendee Prep**
   - Send pre-work assignments (30 min: Pydantic, Blueprints, Git)
   - Confirm local setup (Python 3.10+, VS Code, Git)
   - Provide materials link

---

## ✅ 20 Deliverables by End of Training

**Git & Collaboration** (2)
1. Git strategy document
2. Release notes generator script

**Python Code Architecture** (4)
3. Handler template (Blueprint + Service + DTO)
4. Pydantic model examples
5. Exception handler + logging decorator
6. Type checking config (mypy)

**DevOps & CI/CD** (3)
7. Gap analysis (current vs. proposed)
8. YAML pipeline template (func-app.yml)
9. Artifact versioning strategy

**Release & Rollback** (4)
10. Release strategy document
11. Rollback runbook (3 scenarios)
12. Hotfix fast-track checklist
13. Post-release validation checklist

**Azure Architecture & Messaging** (4)
14. Service Bus producer/consumer pattern
15. Event Grid pattern template
16. Integration decision matrix
17. Retry strategy comparison

**Observability** (3)
18. Structured logging configuration
19. Application Insights queries
20. Alert rules

---

## 🎬 Labs Included (12 Total)

| Lab | Day | Duration | Topic |
|-----|-----|----------|-------|
| 1 | 1 | 30 min | Git workflow simulation (current vs. proposed) |
| 2 | 1 | 90 min | Git practice + automated release notes |
| 3 | 1 | 45 min | Python code refactor |
| 4 | 1 | 75 min | Exception handling + logging decorator |
| 5 | 2 | 60 min | YAML pipeline write from scratch |
| 6 | 2 | 60 min | Artifact versioning + Git tags |
| 7 | 2 | 45 min | Release strategy workshop |
| 8 | 2 | 60 min | Rollback scenarios (3 cases) |
| 9 | 3 | 75 min | Service Bus producer/consumer + DLQ |
| 10 | 3 | 25 min | Event Grid (quick intro) |
| 11 | 3 | 45 min | Artifact build + versioning |
| 12 | 3 | 45 min | Structured logging + observability |

---

## 🛠️ Quick Start for Trainer

1. **Read this README**
2. **Open 01-curriculum-3days-revised.md** – The main agenda
3. **Send 02-pre-training-discovery-guide.md to client** – 2–3 weeks before training
4. **Use 02-pre-training-discovery-guide.md** to prep (2–4 weeks)
5. **Have 03-curriculum-3days.md as quick reference** during delivery
6. **Refer to 00-curriculum-5days-original.md** for deeper optional topics

---

## 🔑 Key Materials for Client

Send to Heineken upfront:
- ✅ Discovery questionnaire (from 02-pre-training-discovery-guide.md)
- ✅ Learning objectives mapping (from 01-curriculum-3days-revised.md)
- ✅ Pricing & engagement summary
- ✅ Pre-work assignments (Pydantic intro, Git rebase tutorial, Azure Blueprints primer)

---

## 📞 Support & Follow-Up

**During Training:** Trainer is present 8 hours/day for 3 days

**Post-Training:** 30 days of async support
- Email/Slack for clarifications
- Help troubleshooting pipeline issues
- Review implementation patterns as team starts coding

**Optional:** Week 4 checkpoint call (2 hours)
- Review team's implementation
- Refine runbooks
- Identify follow-up needs (Durable Functions deep-dive, etc.)

---

## 💡 What If We Don't Have Access Pre-Training?

**Use 02-pre-training-discovery-guide.md Contingencies:**
- Scenario 1: No code access (NDA) → Use generic labs + Day 1 discovery session
- Scenario 2: No pipeline → YAML template provided; adapt Day 2
- Scenario 3: Mixed skill levels → Pre-work assignments + pair programming
- Scenario 4: No Azure access → Use Version A (simulated labs)

**All scenarios still deliver 20 full deliverables.**

---

## 📊 Success Criteria (Post-Training)

**By End of Day 3, team should:**
- ✓ Understand Trunk-Based Development vs. cherry-pick approach
- ✓ Write clean Python Functions (Blueprint + Service pattern)
- ✓ Design a multi-stage CI/CD pipeline in YAML
- ✓ Plan a release calendar + rollback procedures
- ✓ Identify messaging pattern solutions (queues vs. topics vs. Event Grid)
- ✓ Configure observability (logging + alerting)

**Within 30 Days Post-Training:**
- ✓ Week 1: Git workflow live on team's repo
- ✓ Week 2: CI/CD pipeline deployed to Azure DevOps
- ✓ Week 3: First feature deployed via pipeline
- ✓ Week 4: Release runbook validated, hotfix simulation executed

---

## 🎓 Certification

Certificate of completion issued at end of Day 3 to all attendees.

---

**Ready to deliver? Start with 01-curriculum-3days-revised.md**

For questions on preparation, see 02-pre-training-discovery-guide.md

---

v3 – October 2026

# Pre-Training Preparation Package for Heineken DevOps Bootcamp
## Trainer's Discovery & Setup Guide (2–4 Weeks Before Training)

---

# PHASE 1: Discovery & Assessment (Weeks 1–2 Before Training)

## Step 1: Send Discovery Questionnaire to Client (Week 1)

**Goal:** Gather info about current state without needing direct access

**Send this questionnaire 2–3 weeks before training date:**

```
HEINEKEN DEVOPS TRAINING – PRE-TRAINING QUESTIONNAIRE
(Please complete and return by [DATE])

SECTION A: Team & Participants
1. How many developers will attend? ___
2. Their experience level with:
   - Azure Functions: [ ] Beginner [ ] Intermediate [ ] Advanced
   - CI/CD Pipelines: [ ] None [ ] Basic [ ] Moderate
   - Git workflows: [ ] Beginner [ ] Intermediate [ ] Advanced
3. Primary pain points (rank top 3):
   - [ ] Long release cycles (days/weeks)
   - [ ] Manual deployment errors
   - [ ] Merge conflicts from cherry-picking
   - [ ] Unclear who has what version in each environment
   - [ ] Production hotfixes don't sync back to lower envs
   - [ ] Hard to rollback quickly
   - [ ] No observability (hard to troubleshoot issues)
   - [ ] Other: ________________

SECTION B: Current Repository Structure
4. Repository location: [ ] Azure DevOps [ ] GitHub [ ] Other: ___
5. Repository type: [ ] Monorepo [ ] Multiple repos
6. Approximate size: [ ] <10K lines [ ] 10K–100K [ ] 100K+
7. Folder structure (provide tree of top 3 levels)
8. Number of Function Apps: ___
9. Function App hosting model: [ ] Consumption Plan [ ] Premium Plan [ ] Dedicated App Service

SECTION C: Current Git Workflow
10. Current branch strategy (describe)
11. Typical commit message format example
12. Who approves PRs? ___________
13. How long does promotion dev→test→acceptance→prod take? ___________

SECTION D: Current CI/CD (if any)
14. Do you have any pipelines? [ ] Yes [ ] No
15. If yes, provide pipeline details
16. Typical build time: _____ minutes
17. Typical deployment time: _____ minutes
18. How often do deployments fail? [ ] Rarely [ ] Sometimes [ ] Often

SECTION E: Azure Infrastructure
19. Function App names (Dev/Test/Acceptance/Prod): _________________
20. What data stores do you use?
    - [ ] Azure Blob Storage
    - [ ] Cosmos DB
    - [ ] Azure SQL Database
    - [ ] Azure Tables
    - [ ] Other: ___________
21. Do you use Service Bus? [ ] Yes [ ] No
22. Do you use Application Insights? [ ] Yes [ ] No
23. Do you use Azure Key Vault? [ ] Yes [ ] No
24. Do you use Managed Identity? [ ] Yes [ ] No

SECTION F: Release Process
25. Current release frequency: [ ] Daily [ ] Weekly [ ] Biweekly [ ] Monthly [ ] Other: ___
26. Who approves releases at each stage?
27. Release window (time of day): ___________
28. Typical release duration: _____ hours
29. How is release history tracked? [ ] Wiki [ ] Confluence [ ] Spreadsheet [ ] None
30. How often do rollbacks happen? [ ] Never [ ] Rarely [ ] Monthly [ ] Weekly

SECTION G: Code Samples (For Trainer Preparation)
31. Can you provide anonymized samples?
    - [ ] 1 sample Function handler
    - [ ] Current pipeline YAML (if you have one)
    - [ ] Folder structure tree (top-level only)
32. Any parts you want kept private? Yes [ ] No [ ]

SECTION H: Technical Constraints
33. Attendees' local OS: [ ] Windows [ ] Mac [ ] Linux [ ] Mixed
34. Can attendees install software? [ ] Yes [ ] Freely [ ] Only approved apps
35. Network restrictions? [ ] Yes [ ] No
36. For Version B (hands-on Azure):
    - Sandbox subscription access: [ ] Can be granted [ ] Already have [ ] Not available
    - Pre-prod subscription access: [ ] Can be granted [ ] Already have [ ] Not available
    - Who manages Azure access? ___________
    - How long to grant access? _____ days

SECTION I: Success Criteria (Post-Training)
37. What's your #1 goal after this training?
38. Within 30 days post-training, you want to: [select all that apply]
```

**Send to:** Development lead or project manager  
**Deadline:** 2 weeks before training

---

# PHASE 2: Trainer Preparation (Week 2–3 Before Training)

## Strategy: Generic Labs + Customization Option

**Option A: Generic Reference Labs (Fallback)**
- Work completely standalone
- No dependency on client's code
- Realistic but not their exact scenario

**Option B: Customized Labs (If Code Shared)**
- Adapted to client's actual code structure
- Use real Function names, folder structure, data models
- More engaging; closer to production scenario

**Recommendation:** Prepare **both**. Use A as baseline; evolve to B if code is shared.

---

## Generic Sample Function (Use if No Real Code Available)

**Folder Structure:**
```
TaskManagementApp/
├── function_app.py
├── handlers/
├── services/
├── models/
├── requirements.txt
├── local.settings.json
├── tests/
└── README.md
```

Sample messy handler and clean refactored version provided in guide.

---

# PHASE 3: Contingency Planning

## Scenario 1: "We Can't Share Code (NDA)"
- Use generic lab set
- Spend first 90 min of Day 1 doing deep-dive walkthrough
- Adapt labs on-the-fly using their folder names

## Scenario 2: "No Pipeline Currently"
- Generic YAML template provided
- Day 2 adapts YAML to their exact paths
- Ready-to-deploy pipeline as outcome

## Scenario 3: "Mixed Skill Levels"
- Send pre-work assignments to beginners
- Pair programming: beginner + senior per lab
- Day 1 intermediate-to-advanced pace

## Scenario 4: "No Azure Subscription Access"
- Switch to Version A (simulated labs)
- Same 20 deliverables; zero Azure cost

---

# PHASE 4: Week-Before Prep

## Trainer's Pre-Training Checklist (5 Days Before)

- [ ] Review discovery questionnaire responses
- [ ] Customize YAML pipeline (replace names, paths, service connections)
- [ ] Prepare 2–3 code snippets (examples + anti-patterns)
- [ ] Record or prepare screen captures
- [ ] Create personalized scenarios
- [ ] Prepare talking points
- [ ] Test all lab materials

---

# Attendee Pre-Work Assignments (1 Week Before)

**MANDATORY (30 min):**
- Watch "Pydantic for Data Validation" (10 min)
- Read "Azure Functions Blueprints" primer (10 min)
- Practice one Git rebase + merge (10 min)

**OPTIONAL (Recommended, 20 min):**
- Skim "Structured Logging Best Practices"
- Review team's current .gitignore

**BRING TO TRAINING:**
- Python 3.10+, VS Code, Git installed
- Local.settings.json from your team
- One pain point you want solved

---

# Summary: How to Prepare WITHOUT Pre-Access

| Phase | Timeline | Action | Outcome |
|-------|----------|--------|---------|
| **Discovery** | Weeks 1–2 | Send questionnaire + pre-call | Understand pain points, current state |
| **Fallback Labs** | Week 2 | Prepare generic but realistic samples | Labs work even without their code |
| **Customization** | Week 2–3 | Adapt YAML + code examples (if code shared) | Day 1 feels customized + real |
| **Contingency** | Week 3 | Plan for "no access" scenario | Day 1 includes 2-hour discovery |
| **Materials** | Days 5–1 before | Record demos, test labs, prep scenarios | Trainer ready to adapt on-the-fly |
| **Training Starts** | Day 1 | If needed, spend 2 hours discovering their repo | Adapt remaining 3 days accordingly |

---

**You CAN deliver an excellent, customized training without pre-access.**  
**The key: Ask smart questions upfront; prepare flexible labs; be ready to adapt Day 1.**

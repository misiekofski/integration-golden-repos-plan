# Day 2 Exercises: DevOps + CI/CD + Release Strategy
## 4 Hands-On Labs (7 Hours)

**Learning Objectives:**
- Objective #3: DevOps Practices vs Current Model (gap analysis)
- Objective #5: Automate Deployments (CI/CD pipeline)
- Objective #4: Release Strategy (patterns, rollback)

---

## LAB 5: YAML Pipeline Build from Scratch
**Duration:** 60 minutes | **Time:** 11:00–12:00

### Objective
Attendees write a multi-stage Azure Pipelines YAML from scratch.

### Starting Point
No pipeline yet. Team currently rebuilds per environment manually.

### Background (Theory Recap – 5 min)

**Pipeline Stages:**
```
Commit to main
  ↓ (trigger)
Lint (pylint, black)
  ↓
Unit Test (pytest + coverage)
  ↓
Build Artifact (ZIP)
  ↓
Deploy Dev (automatic)
  ↓
Approval Gate
  ↓
Deploy QA (automatic)
  ↓
(More approvals for staging/prod)
```

---

### PART A: Skeleton Provided (5 min)

**Trainer gives attendees:**

```yaml
# azure-pipelines.yml (skeleton)
# Attendees fill in the blanks (marked as ???)

trigger:
  branches:
    include:
      - main
  paths:
    include:
      - src/workers/**  # Monorepo path scoping

pr:
  branches:
    include:
      - main

pool:
  vmImage: ???  # Attendees fill in

variables:
  pythonVersion: ???
  artifactName: ???

stages:
- stage: ???  # Attendees name this stage
  displayName: 'Lint & Format'
  jobs:
  - job: LintJob
    displayName: 'Pylint & Black'
    steps:
    - task: UsePythonVersion@0
      inputs:
        versionSpec: '$(pythonVersion)'
    - script: ???  # Attendees write the command
      displayName: 'Install dependencies'
    - script: ???  # Attendees write linting command
      displayName: 'Run pylint'
    - script: ???  # Attendees write format check
      displayName: 'Check black formatting'

- stage: ???  # Unit Test stage
  displayName: 'Unit Tests'
  jobs:
  - job: TestJob
    displayName: 'Run pytest'
    steps:
    - task: UsePythonVersion@0
      inputs:
        versionSpec: '$(pythonVersion)'
    - script: ???
      displayName: 'Install test dependencies'
    - script: ???
      displayName: 'Run tests with coverage'
    - task: PublishCodeCoverageResults@1
      inputs:
        codeCoverageTool: 'Cobertura'
        summaryFileLocation: ???  # Attendees fill in

- stage: ???  # Build Artifact stage
  displayName: 'Build Artifact'
  dependsOn: [???]  # Depends on what?
  condition: succeeded()
  jobs:
  - job: BuildJob
    displayName: 'Create ZIP Artifact'
    steps:
    - task: ArchiveFiles@2
      inputs:
        rootFolderOrFile: ???
        includeRootFolder: false
        archiveFile: ???
    - task: PublishBuildArtifacts@1
      inputs:
        pathToPublish: $(Build.ArtifactStagingDirectory)
        artifactName: $(artifactName)

- stage: ???  # Deploy to Dev
  displayName: 'Deploy to Dev'
  dependsOn: [???]
  condition: succeeded()
  jobs:
  - deployment: DeployFunctionDev
    displayName: 'Deploy Function App'
    environment: ???
    strategy:
      runOnce:
        deploy:
        - task: AzureFunctionApp@2
          inputs:
            connectedServiceNameARM: ???
            appType: 'functionApp'
            appName: ???
            package: $(Pipeline.Workspace)/**/*.zip

- stage: ???  # Approval Gate
  displayName: 'Approval Gate: Deploy to QA'
  dependsOn: [???]
  condition: succeeded()
  jobs:
  - job: WaitForValidation
    displayName: 'Manual Approval'
    pool: server
    steps:
    - task: ManualValidation@0
      inputs:
        notifyUsers: ???
        instructions: 'Validate in Dev. Check Application Insights logs.'
        onTimeout: ???

- stage: ???  # Deploy to QA
  displayName: 'Deploy to QA'
  dependsOn: [???]
  condition: succeeded()
  jobs:
  - deployment: DeployFunctionQA
    displayName: 'Deploy Function App'
    environment: ???
    strategy:
      runOnce:
        deploy:
        - task: AzureFunctionApp@2
          inputs:
            connectedServiceNameARM: ???
            appType: 'functionApp'
            appName: ???
            package: $(Pipeline.Workspace)/**/*.zip
```

---

### PART B: Attendees Fill In the Blanks (40 min)

**Guiding Questions:**

1. **What's a good pool image?**
   - A: `ubuntu-latest` (good for Python)

2. **What Python version?**
   - A: `3.10` (matches their local setup)

3. **Artifact name?**
   - A: `cwp-workers` (Connected Worker Platform)

4. **Lint commands?**
   - A: `pip install pylint black` then `pylint src/workers/**/*.py --fail-under=8.0`

5. **Test command?**
   - A: `pytest src/workers/tests/ --cov=src/workers --cov-fail-under=80 --cov-report=xml`

6. **Archive root folder?**
   - A: `src/workers`

7. **Archive file name?**
   - A: `$(Build.ArtifactStagingDirectory)/cwp-workers-$(Build.BuildNumber).zip`

8. **Service connection?**
   - A: `$(AzureServiceConnection)` (variable set in Azure DevOps)

9. **Approval notifier?**
   - A: Team's email list

10. **Timeout for approval?**
    - A: `reject` (fail the pipeline if approval takes >8 hours)

---

### PART C: Peer Review (10 min)

**Attendees pair up:**
- Review each other's YAML
- Check for:
  - ✅ All stages have meaningful names
  - ✅ Dependencies are correct (lint → test → build → deploy)
  - ✅ Approval gate between Dev and QA
  - ✅ Path scoping (only triggers on changes to `/src/workers/`)
  - ✅ Coverage threshold (>80%)

**Common Mistakes to Catch:**
- Missing `dependsOn` (stages run in parallel instead of sequence)
- No `condition: succeeded()` (continues even if previous stage failed)
- Coverage percentage too low

---

### PART D: Commit to Repo (5 min)

```bash
# Attendees commit their pipeline
git checkout -b md/feature/ci-pipeline
cp azure-pipelines.yml src/workers/

git add src/workers/azure-pipelines.yml
git commit -m "[FEATURE] Add multi-stage CI/CD pipeline"
git push origin md/feature/ci-pipeline

# In real scenario, this PR would trigger the pipeline
# Pipeline validates itself: Can it parse YAML? Does it have all required fields?
```

---

### Deliverable
**Production-ready Azure Pipelines YAML** with:
- ✅ 6 stages (Lint → Test → Build → Deploy Dev → Approval → Deploy QA)
- ✅ Path scoping (monorepo support)
- ✅ Approval gates
- ✅ Artifact versioning
- ✅ Ready to customize and deploy

---

## LAB 6: Artifact Versioning + Git Tag Simulation
**Duration:** 60 minutes | **Time:** 13:30–14:30

### Objective
Understand immutable artifacts and versioning strategy.

### Problem Statement (5 min)

**Current State (Manual):**
```
Developer: "I want to deploy the latest code"
DevOps: "Which code? Dev has version A, QA has version B, Prod has version C"
Developer: "The one we tested last week..."
DevOps: "I don't know which that is"
```

**Goal:** Every version tagged and traceable.

---

### PART A: Semver Strategy (10 min)

**Semantic Versioning:**
- Format: `MAJOR.MINOR.PATCH` (e.g., `1.2.3`)
- Increment:
  - MAJOR: Breaking change (v2.0.0)
  - MINOR: New feature (v1.2.0)
  - PATCH: Bug fix (v1.2.3)

**For Connected Worker Platform:**
```
v1.0.0 - Initial release
v1.0.1 - Bug fix (SAP field mapping)
v1.1.0 - New feature (worker validation)
v1.1.1 - Another bug fix
v2.0.0 - Major refactor (breaking change)
```

---

### PART B: Git Tags Simulation (30 min)

**Scenario:** Attendees are at commit `abc1234`. This code was tested in QA. Time to release to Prod.

**Attendees Execute:**

```bash
# 1. Current state: Dev code
git checkout main
git log --oneline | head -3
# Output:
# abc1234 [FEATURE] Add worker validation
# abc1200 [FIX] Handle SAP timeout
# abc1100 Previous release (v1.0.0)

# 2. View previous version tag
git tag
# Output:
# v1.0.0
# v1.0.1

# 3. Determine new version
# v1.0.0 → v1.1.0 (added new feature: worker validation)
new_version='v1.1.0'

# 4. Tag current commit
git tag $new_version abc1234
git tag  # View all tags
# Output:
# v1.0.0
# v1.0.1
# v1.1.0  ← New tag

# 5. Push tag to remote
git push origin $new_version

# 6. In Azure Pipelines: Deploy specific tag
# (Trainer demonstrates)
# Build parameter: -version v1.1.0
# Pipeline fetches code at tag v1.1.0
# Builds artifact: cwp-workers-v1.1.0-build-789.zip
# Deploys to Prod
```

---

### PART C: Artifact Naming (10 min)

**Strategy:**
```
cwp-workers-{semver}-{build-number}.zip

Examples:
- cwp-workers-v1.0.0-build-100.zip
- cwp-workers-v1.1.0-build-150.zip
- cwp-workers-v1.1.1-build-175.zip
```

**Benefits:**
- ✅ Version embedded in filename
- ✅ Build ID links to Azure Pipelines execution
- ✅ Easy to identify which version is deployed
- ✅ Supports rollback (just redeploy old artifact)

---

### PART D: Rollback Simulation (5 min)

**Scenario:** v1.1.0 deployed to Prod. Error rate spiked. Rollback to v1.0.1.

**Execute:**

```bash
# 1. Identify last known-good version
git tag -l | sort -V | tail -3
# Output:
# v1.0.0
# v1.0.1  ← Known-good version
# v1.1.0  ← Problematic

# 2. In Azure Pipelines: Deploy previous artifact
# Pipeline parameter: -version v1.0.1
# Azure DevOps artifact store:
#   → Fetch cwp-workers-v1.0.1-build-125.zip (bytewise identical to original)
#   → Deploy to Prod
# Result: Prod running v1.0.1 again

# 3. Time to rollback: < 2 minutes
# Why? No rebuild; artifact already exists and is immutable
```

---

### Deliverable
**Versioning Strategy Document:**
```markdown
# Artifact Versioning Strategy

## Semver Format
- MAJOR.MINOR.PATCH (e.g., v1.2.3)
- Increment PATCH for bug fixes
- Increment MINOR for new features
- Increment MAJOR for breaking changes

## Artifact Naming
cwp-workers-{semver}-{build-number}.zip

## Release Cadence
- Weekly releases (Monday 10:00 UTC)
- Version tags created on main branch
- Artifacts stored in Azure Pipelines for 90 days

## Rollback Procedure
1. Identify last known-good version (v1.0.1)
2. Fetch artifact from Azure Pipelines artifact store
3. Redeploy to Prod
4. Time to recovery: <2 minutes
```

---

## LAB 7: Release Strategy Workshop
**Duration:** 45 minutes | **Time:** 14:30–15:15

### Objective
Team designs Heineken's specific release calendar and gates.

### Facilitated Discussion (45 min)

**Trainer Poses Questions. Team Discusses & Decides:**

1. **Release Cadence**
   - Q: "How often should you release?"
   - Options:
     - ✓ Weekly (faster feedback, smaller changes)
     - ✓ Biweekly (easier planning, more stable)
     - ✓ On-demand (event-driven, risky)
   - Heineken's likely answer: **Weekly (Monday 10:00 UTC)**

2. **Approval Gates**
   - Q: "Who approves progression through environments?"
   - Mapping:
     - Dev → QA: Automatic (developers)
     - QA → Staging: Tech lead approval (1 hour window)
     - Staging → Prod: Engineering lead + Ops lead (2-hour window)
   - Window: Monday 08:00–12:00 UTC

3. **Versioning Strategy**
   - Q: "Semver or timestamp?"
   - Decision: **Semver (v1.2.3)** + build number
   - Increment MINOR weekly; PATCH for hotfixes

4. **Rollback Triggers**
   - Q: "When do you rollback vs. hotfix forward?"
   - Rules:
     - **Rollback if:** Error rate >5% for 5 min
     - **Rollback if:** Data corruption detected
     - **Hotfix if:** Non-critical issue (small percentage error increase)
     - **Rollback decision:** On-call engineer + Ops lead

5. **Hotfix Fast-Track**
   - Q: "What if a critical bug is found in Prod on Tuesday?"
   - Process:
     - Branch hotfix from main
     - Test in Staging (abbreviated: 1 hour, not 24 hours)
     - Deploy to Prod immediately (approval via Slack)
     - Cherry-pick back to dev/qa (sync after)

6. **Release Communication**
   - Q: "Who needs to know about each release?"
   - Notify:
     - ✓ Slack #releases channel (deployment events)
     - ✓ Email to leadership (weekly release summary)
     - ✓ Confluence release notes (auto-generated from commits)

7. **Release Sign-Off**
   - Q: "Who signs off? What's the checklist?"
   - Sign-off checklist:
     - [ ] Code reviewed + merged to main
     - [ ] All tests passing
     - [ ] Coverage >80%
     - [ ] Release notes generated
     - [ ] Staging tested (no errors for 1 hour)
     - [ ] On-call engineer on-duty for next 4 hours post-deploy
     - [ ] Rollback plan documented

---

### Deliverable

**Release Strategy Document (1–2 pages):**

```markdown
# Connected Worker Platform – Release Strategy

## Release Schedule
- **Cadence:** Weekly, every Monday 10:00 UTC
- **Approval Window:** Monday 08:00–12:00 UTC
- **Deployment Cutoff:** Monday 12:00 UTC
- **Rollback Window:** Monday 12:00–16:00 UTC (on-call available)

## Versioning
- Semver format: v1.2.3
- Increment MINOR weekly
- Increment PATCH for hotfixes
- Git tag each release: `git tag v1.2.3 && git push origin v1.2.3`

## Environment Progression
Dev → QA → Staging → Prod

| To | Approval | Approver | Window |
|----|----------|----------|--------|
| QA | Auto | (none) | — |
| Staging | Required | Tech lead | 1 hour |
| Prod | Required | Eng + Ops | 2 hours |

## Release Sign-Off Checklist
- [ ] All PRs merged and reviewed
- [ ] CI/CD pipeline passing (lint, test, build, deploy to Dev/QA)
- [ ] Test coverage >80%
- [ ] Release notes generated from commits
- [ ] Staging validation (1 hour of monitoring, no errors)
- [ ] On-call engineer on-duty for next 4 hours
- [ ] Rollback plan prepared (known-good version: v1.1.5)

## Hotfix Fast-Track (Urgent Issues)
1. Branch from main: `git checkout -b hotfix/urgent-fix main`
2. Fix + test locally
3. Deploy to Staging (abbreviated testing: 30 min)
4. Deploy to Prod (approval via Slack, not email)
5. Cherry-pick back to dev/qa (prevent divergence)
6. Full release notes in next weekly release

## Rollback Procedure
**Trigger:** Error rate >5% for 5 minutes (auto-alert)

1. **Decide:** Rollback vs. hotfix forward?
   - Rollback if: Bug in new code
   - Hotfix if: Bug in data or configuration
   
2. **Execute Rollback:**
   ```bash
   # Identify last known-good version
   git tag -l | sort -V | tail -2
   # v1.1.5 (current, problematic)
   # v1.1.4 (last known-good)
   
   # Redeploy v1.1.4
   az functionapp deployment source config-zip \
     --resource-group prod-rg \
     --name cwp-workers-prod \
     --src-url <artifact-store-url>/cwp-workers-v1.1.4-build-500.zip
   ```

3. **Validate:** Check error rate in Application Insights + New Relic
   
4. **Communicate:** Notify #releases Slack channel

**Time to Recovery:** <5 minutes

## Release Success Criteria
- ✓ Deployment completed without errors
- ✓ Error rate <1% for 1 hour post-deploy
- ✓ Data freshness (Prod receiving SAP updates normally)
- ✓ All monitored endpoints responding

## Post-Release Window
- Monitor for 4 hours (on-call available)
- If issues detected: Escalate to hotfix decision
- After 4 hours: Declare release stable, on-call stands down
```

---

## LAB 8: Rollback Scenarios (3 Cases)
**Duration:** 60 minutes | **Time:** 15:30–16:30

### Objective
Practice 3 rollback scenarios. Team decides: When to rollback? When to hotfix forward?

### Setup (5 min)

**Trainer sets scene:** You just deployed v1.2.0 to Prod (Monday 12:30 UTC). Monitoring dashboards show issues. What do you do?

---

### SCENARIO 1: Bug in New Code (Rollback)
**Time: 10 min**

**Situation:**
```
Timeline:
12:30 UTC: Deployed v1.2.0 to Prod
12:35 UTC: Application Insights alert: "Error rate spiked to 8%"
12:36 UTC: Logs show: "KeyError: 'worker_id' in models/worker.py line 42"
12:37 UTC: You realize: "The new field mapping introduced in v1.2.0 is breaking data parsing"
```

**Decision Tree:**
```
Is it a code bug? YES
Is it in new code? YES
Can we fix it quickly? NO (code review + test + deploy = 30 min)
Can we afford 30 min of errors? NO (business impact)
→ ROLLBACK
```

**Attendees Execute:**

```bash
# 1. Decision call (imagine conference call)
echo "Decision: ROLLBACK to v1.1.5"

# 2. Identify last known-good version
git log --oneline | grep -E "^[a-f0-9]+ v1\."
# v1.1.5 deployed on Friday, no reported errors

# 3. Prepare artifact for deployment
# (Trainer shows)
# Artifact store has: cwp-workers-v1.1.5-build-450.zip (immutable)

# 4. Execute rollback command
# (Simulated)
az functionapp deployment source config-zip \
  --resource-group cwp-prod-rg \
  --name cwp-workers-prod \
  --src-url <artifact-store-url>/cwp-workers-v1.1.5-build-450.zip

echo "Rollback initiated"

# 5. Monitor
# Application Insights shows error rate dropping
# 12:40 UTC: Error rate back to <1%
# Declare rollback successful

# 6. Notify
# Slack #releases: "🚨 Rolled back v1.2.0 → v1.1.5 due to data parsing bug"

# 7. Post-mortem (later)
# Why wasn't this caught in QA?
# Root cause: QA test data didn't have the new field
```

**Learning:** "Rollback is fastest recovery for code bugs. Immutable artifacts enable quick recovery."

---

### SCENARIO 2: Transient Error (Retry, Not Rollback)
**Time: 10 min**

**Situation:**
```
Timeline:
12:30 UTC: Deployed v1.2.0 to Prod
12:45 UTC: Alert: "SAP API timeout errors"
12:46 UTC: Logs show: "SAP timeout after 5 sec (transient, not a code bug)"
12:47 UTC: Check SAP status → "SAP infrastructure maintenance (expected, 1 hour)"
```

**Decision Tree:**
```
Is it a code bug? NO
Is it transient/external? YES (SAP maintenance)
Will it self-resolve? YES (SAP maintenance ends 13:30)
Can we hotfix to improve retry logic? YES
→ HOTFIX FORWARD (improve backoff) OR WAIT
```

**Attendees Discuss:**

```
Option A: Rollback to v1.1.5
- Pro: Eliminates errors immediately
- Con: Wastes v1.2.0 (no new features available)

Option B: Hotfix in v1.2.0
- Pro: Keeps new features available
- Con: Takes time (15 min to fix, test, deploy)

Option C: Wait for SAP to recover
- Pro: No deployment needed
- Con: Errors continue for 1 hour, may trigger false rollback alarm

DECISION: Hotfix (Option B)
- Improve exponential backoff in SAP service
- Test locally (5 min)
- Deploy v1.2.1-hotfix (10 min)
- Monitor (15 min)
```

**Attendees Execute:**

```bash
# 1. Decision
echo "Decision: HOTFIX FORWARD (improve retry logic)"

# 2. Branch hotfix
git checkout -b hotfix/sap-timeout-retry main

# 3. Edit code (improve backoff)
cat << 'EOF' > services/sap_client.py
class SAPClient:
    @exponential_backoff(max_retries=5, base_wait=2)  # ← Changed from 3 retries, 1 sec
    def fetch_worker(self, worker_id):
        # Retry with more patience (2→4→8→16→32 seconds)
        return requests.get(..., timeout=10)
EOF

# 4. Test
pytest services/tests/test_sap_client.py

# 5. Tag as hotfix
git tag v1.2.1-hotfix

# 6. Deploy to Prod
# Pipeline detects tag, builds, deploys

# 7. Monitor
# SAP timeouts reduce (more retries succeed)
# When SAP maintenance ends, error rate → 0%

echo "Hotfix successful. Kept v1.2.0 features available."
```

**Learning:** "Transient errors don't always need rollback. Improve retry logic and wait if possible."

---

### SCENARIO 3: Data Corruption (Careful Rollback)
**Time: 10 min**

**Situation:**
```
Timeline:
12:30 UTC: Deployed v1.2.0 to Prod
13:00 UTC: Alert: "Data mismatch detected"
13:01 UTC: Logs show: "Worker records updated with NULL values"
13:02 UTC: Check Prod database: 500 records corrupted by new v1.2.0 code
```

**Decision Tree:**
```
Is it a code bug? YES
Did it corrupt data? YES
Can we rollback safely? MAYBE
→ Rollback PLUS manual data recovery
```

**Attendees Discuss:**

```bash
# 1. Decision
echo "Decision: ROLLBACK + MANUAL DATA RECOVERY"

# 2. Execute rollback (as before)
# Rollback prevents NEW corruption

# 3. BUT: Already-corrupted records need fixing
# Option A: Query corrupted records, fix in database (manual SQL)
# Option B: Replay from backup
# Option C: Partial rollback (fix only affected fields)

# Attendees discuss: Which is safest?
# Answer: Option A (manual SQL) allows verification before fix
```

**Recovery Steps:**

```bash
# Step 1: Rollback application
# (As in Scenario 1)

# Step 2: Identify corrupted records
# SQL query (in database)
SELECT * FROM workers WHERE updated_at > '2025-03-15 12:30' 
  AND (field_a IS NULL AND field_b IS NOT NULL);
# Found 500 records

# Step 3: Restore from backup
# Last backup: 12:30 UTC (before deployment)
# Restore those 500 records' values

# Step 4: Verify restoration
SELECT COUNT(*) FROM workers WHERE updated_at > '2025-03-15 12:30';
# Should be 0 or very small

# Step 5: Redeploy v1.2.0 (with bug fixed)
# Or deploy v1.1.5 if bug is complex
```

**Learning:** "Data corruption requires rollback + manual recovery. Test data transformations thoroughly."

---

### Deliverable

**Rollback Runbook (1–2 pages):**

```markdown
# Rollback Decision & Execution Runbook

## Decision Tree

```
Issue Detected
├─ ERROR RATE > 5%?
│  ├─ YES → Check: Is it code bug or external?
│  │  ├─ Code bug → ROLLBACK (see Procedure A)
│  │  └─ External (SAP timeout, network) → HOTFIX FORWARD (see Procedure B)
│  └─ NO → Continue monitoring
└─ DATA CORRUPTION?
   └─ YES → ROLLBACK + DATA RECOVERY (see Procedure C)
```

## Procedure A: Rollback (Code Bug)

**Time to execute:** <5 minutes

1. **Declare rollback decision**
   - Notify #releases: "🚨 Initiating rollback v1.2.0 → v1.1.5"

2. **Get last known-good version**
   ```bash
   git tag -l | sort -V | tail -2
   ```

3. **Identify artifact**
   - Artifact name: `cwp-workers-v1.1.5-build-450.zip`
   - Status: Verified-good (in production for 3 days, no errors)

4. **Deploy**
   ```bash
   az functionapp deployment source config-zip \
     --resource-group cwp-prod-rg \
     --name cwp-workers-prod \
     --src-url <artifact-store>/cwp-workers-v1.1.5-build-450.zip
   ```

5. **Verify**
   - Wait 2 minutes for functions to restart
   - Check Application Insights: Error rate < 1%?
   - Check New Relic: Latency normal?
   - YES → Declare rollback successful
   - NO → Page on-call engineer (potential infrastructure issue)

6. **Communicate**
   - Slack: "✅ Rollback complete. Prod running v1.1.5"
   - Email: Release team (notification only)

## Procedure B: Hotfix Forward (Transient Error)

**When to use:** External error (SAP timeout, network blip), not code bug

**Time to execute:** 15–20 minutes

1. **Decide: Will it self-resolve?**
   - SAP maintenance expected to end at 13:30? WAIT
   - Network issue (unknown duration)? HOTFIX

2. **Hotfix execution**
   ```bash
   git checkout -b hotfix/issue-description main
   # Fix code (e.g., improve retry logic)
   git add -A
   git commit -m "[HOTFIX] Improve SAP retry backoff"
   git tag v1.2.1-hotfix
   git push origin hotfix/issue-description v1.2.1-hotfix
   ```

3. **Deploy via pipeline**
   - Pipeline sees tag, builds, deploys
   - Monitoring confirms error rate decreases

4. **Communicate**
   - Slack: "Deployed v1.2.1-hotfix (improved SAP retry logic)"

## Procedure C: Rollback + Data Recovery (Data Corruption)

**When to use:** Rollback prevents new corruption, but existing data is damaged

**Time to execute:** 20–30 minutes

1. **Rollback (as Procedure A)**

2. **Identify corrupted records**
   ```sql
   SELECT COUNT(*) FROM workers 
   WHERE updated_at > '2025-03-15 12:30';
   ```

3. **Restore from backup**
   - Last good backup: 12:30 UTC (before deployment)
   - Restore those records to backup version

4. **Verify**
   - Check count of restored records
   - Spot-check data values
   - Confirm no additional corruption

5. **Communicate**
   - Slack: "Rolled back v1.2.0. Recovered 500 data records from backup."
   - Ops team: "Backup restoration complete. Data integrity verified."

## On-Call Escalation

If rollback doesn't resolve issue:
1. Page on-call engineer (PagerDuty)
2. Conference call: 3-way (developer, ops, engineering lead)
3. Investigate: Is it infrastructure? Database? Solace? SAP?
4. Decide: Further rollback, infrastructure restart, or escalation

## Post-Incident

1. **Root cause analysis** (within 24 hours)
2. **Update runbooks** (if needed)
3. **Test scenario** (prevent recurrence)
4. **Communicate** (team + leadership)
```

---

## Day 2 Summary

| Lab | Time | Objective | Deliverable |
|-----|------|-----------|-------------|
| 5 | 60 min | Build CI/CD pipeline YAML | Production pipeline |
| 6 | 60 min | Versioning + immutable artifacts | Versioning strategy |
| 7 | 45 min | Release strategy workshop | Release strategy doc |
| 8 | 60 min | Rollback scenarios | Rollback runbook |

**Total:** 225 minutes = 3.75 hours hands-on + 1 hour breaks + lunch

**End-of-Day Deliverables:**
1. ✅ Azure Pipelines YAML (ready to deploy)
2. ✅ Artifact versioning strategy
3. ✅ Release strategy document (calendar, gates, approval)
4. ✅ Rollback runbook (3 scenarios with procedures)
5. ✅ Hotfix fast-track checklist
6. ✅ Post-release validation checklist

**Success Criteria:** Attendees understand full release lifecycle (dev → QA → staging → prod) and can execute rollback in <5 minutes.

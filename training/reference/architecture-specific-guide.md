# Connected Worker Platform – Training Architecture Mapping
## How the 3-Day DevOps Bootcamp Applies to Your Actual Tech Stack

---

## 🏗️ Your Current Architecture

```
SAP (Data Source)
  ↓ (business data)
Solace (Message Middleware) ← Integration Layer
  ↓ (message queue)
Azure Functions (Python Backend) ← We train this
  ↓ (API responses + computed results)
Power BI / Paraframe (Frontend + Reporting)
  ↓ (analytics data)
Power BI (Reporting & Analytics)

DevOps Pipeline:
GitHub / Azure Repos → CI/CD (Azure Pipelines) → Azure Artifacts → Azure Functions

Monitoring:
Application Insights + New Relic (observability)

Security:
Azure Key Vault (secrets) + Azure RBAC (access control)
```

---

## 🎯 Training Focus for Your Stack

### **Day 1: Git + Python Architecture**
**Your Scenario:** Connected Worker Platform Python Functions

**Real Examples in Training:**
- **Git Workflow:** Working with GitHub/Azure Repos for your monorepo
- **Python Patterns:** Azure Functions that:
  - Accept Solace queue messages
  - Transform SAP business data
  - Return results for Power BI
- **Pydantic Models:** Validate incoming SAP data structure
- **Exception Handling:** Handle Solace connection failures, SAP timeouts
- **Logging:** Track data flow SAP → Solace → Functions → Power BI

**Sample Function (Refactored):**
```python
# handlers/worker_data_handler.py
from services.worker_service import WorkerService
from models.schemas import WorkerDataRequest
from core.logging import handle_errors_and_log

@bp.function_route(route='workers/{worker_id}', methods=['GET'])
@handle_errors_and_log
def get_worker(req: func.HttpRequest, worker_id: str) -> func.HttpResponse:
    """Fetch Connected Worker data from SAP via cache"""
    # Retrieve from cache (Solace) or SAP
    worker = WorkerService.get_worker(worker_id)
    return func.HttpResponse(json.dumps(worker), status_code=200)

@bp.function_route(route='workers', methods=['POST'])
@handle_errors_and_log
def process_worker_event(req: func.HttpRequest) -> func.HttpResponse:
    """Process worker event from Solace queue"""
    payload = WorkerDataRequest(**req.get_json())
    result = WorkerService.process_event(payload)
    return func.HttpResponse(json.dumps(result), status_code=202)
```

**Deliverable:** Production-ready handler template for your Functions

---

### **Day 2: DevOps + CI/CD + Release**
**Your Scenario:** Automating deployments to your Azure Functions (SAP integration flow)

**Gap Analysis (Current vs. Proposed):**

| Aspect | Current (Manual) | Proposed (Automated) |
|--------|------------------|----------------------|
| **Source Control** | Ad-hoc commits to GitHub/Azure Repos | Trunk-Based Development + feature branches |
| **Testing** | Manual SAP testing in each environment | Automated lint + unit + Solace integration tests in pipeline |
| **Build** | Rebuild per environment (risk: code divergence) | Build once, promote same artifact |
| **Deployment** | Manual Azure portal clicks | Azure Pipelines → auto-deploy to Functions |
| **Secrets** | Hardcoded SAP credentials or portal access | Azure Key Vault + Managed Identity |
| **Rollback** | Git revert + redeploy (slow, risky) | Redeploy previous artifact (<2 min) |
| **Monitoring** | Check Application Insights manually | Application Insights + New Relic dashboards + alerts |

**Sample YAML Pipeline:**
```yaml
# pipeline-worker-functions.yml
trigger:
  branches:
    include:
      - main
  paths:
    include:
      - src/workers/**

stages:
- stage: Lint
  jobs:
  - job: LintJob
    steps:
    - script: pylint src/workers/**/*.py --fail-under=8.0

- stage: UnitTest
  jobs:
  - job: TestJob
    steps:
    - script: pytest src/workers/tests/ --cov=src/workers --cov-fail-under=80

- stage: BuildArtifact
  jobs:
  - job: BuildJob
    steps:
    - task: ArchiveFiles@2
      inputs:
        rootFolderOrFile: src/workers
        archiveFile: $(Build.ArtifactStagingDirectory)/workers-$(Build.BuildNumber).zip

- stage: DeployDev
  jobs:
  - deployment: DeployFunctionDev
    environment: 'Dev-SAP-Integration'
    strategy:
      runOnce:
        deploy:
        - task: AzureFunctionApp@2
          inputs:
            appName: 'cwp-workers-function-dev'
            package: $(Pipeline.Workspace)/**/*.zip

- stage: ApprovalQA
  jobs:
  - job: WaitForValidation
    pool: server
    steps:
    - task: ManualValidation@0
      inputs:
        notifyUsers: 'integration-leads@company.com'
        instructions: 'Verify SAP data flow in Dev. Check logs in Application Insights.'

- stage: DeployQA
  # ... Deploy to QA/Test
```

**Release Strategy for Your Platform:**
- **Cadence:** Weekly (Monday 10:00 UTC)
- **Approval Chain:**
  - Dev → QA: Automated (no approval)
  - QA → Staging: Tech lead approval
  - Staging → Production: Engineering + Operations approval
- **Rollback Trigger:** If SAP data flow error rate >5% in 5-minute window
- **Testing Window:** 24 hours in QA before prod release

**Deliverables:**
- Azure Pipelines YAML for your Functions
- Release runbook (SAP integration specific)
- Rollback procedures

---

### **Day 3: Messaging + Observability + Integration**
**Your Scenario:** Solace messaging + Reliable SAP integration

**Messaging Patterns for Connected Worker:**

**Pattern 1: Solace Queue (SAP Events)**
```
SAP Data Change
  ↓ (publishes event)
Solace Queue (sapdatatopic)
  ↓ (durable, ordered)
Azure Function Consumer
  ↓ (transforms data)
Power BI / Cache
```

**Use Case:** Worker status change → Solace → Function processes → Updates Power BI

**Retry Strategy for Your Setup:**
- **In-App Exponential Backoff:** 
  - Transient SAP API timeouts (1–3 retries, 2-second backoff)
- **Solace Auto-Retry:**
  - Message delivery guarantees (at-least-once)
  - Dead-Letter Queue for poison pills
- **Durable Functions:**
  - Multi-step SAP workflows (fetch → validate → transform → persist)
  - Wait for approval steps

**Sample Solace Consumer (Azure Function):**
```python
# handlers/solace_consumer.py
import azure.functions as func
from services.sap_service import SAPService
from core.logging import handle_errors_and_log

@app.queue_trigger(arg_name="msg", queue_name="sapdatatopic")
@handle_errors_and_log
def process_sap_event(msg: func.InputStream) -> None:
    """
    Consume SAP data events from Solace
    Resilient to transient failures with retries
    """
    try:
        event_data = json.loads(msg.getvalue())
        correlation_id = event_data.get('correlation_id')
        
        # Log with correlation ID
        logger.info(f"Processing SAP event {correlation_id}", 
                   extra={'correlation_id': correlation_id})
        
        # Transform & persist
        result = SAPService.transform_event(event_data)
        
        # Send to Power BI or cache
        logger.info(f"Event {correlation_id} processed successfully",
                   extra={'correlation_id': correlation_id})
    
    except Exception as e:
        # Solace auto-retry; if max retries, goes to DLQ
        logger.error(f"Failed to process event: {str(e)}", exc_info=True)
        raise  # Let Solace retry
```

**Observability for Your Platform:**

**Application Insights Queries:**
```kusto
# Track SAP data flow latency
customEvents
| where name == "sap_transform_complete"
| summarize P95=percentile(duration_ms, 95) by bin(timestamp, 1h)

# Monitor Solace queue depth
customMetrics
| where name == "solace_queue_depth"
| timechart avg(value) by tostring(customDimensions.queue_name)

# Error rate by integration type
customEvents
| where name == "integration_error"
| summarize ErrorCount=count() by tostring(customDimensions.source)
| sort by ErrorCount desc
```

**New Relic Dashboard:**
- Request latency (SAP API calls)
- Solace message throughput
- Function execution duration
- Error rates + root causes

**Alert Rules:**
- SAP data flow lag >5 minutes → Alert DevOps
- Solace queue depth >1000 → Alert integration team
- Function error rate >2% → Page on-call

**Deliverables:**
- Solace producer/consumer patterns
- Error handling + retry logic for SAP timeouts
- Application Insights + New Relic queries
- Alert rules for your integration flow

---

## 📋 Customized Deliverables (Specific to Your Stack)

### Git & Collaboration
1. **GitHub/Azure Repos branching strategy** (for Connected Worker repo)
2. **Release notes generator** (pull from commit messages, track SAP integration releases)

### Python Code Architecture
3. **Azure Functions handler template** (Solace consumer, SAP API caller)
4. **Pydantic models** (SAP data validation schemas)
5. **Exception handler decorator** (timeout handling for SAP calls, Solace errors)
6. **Type checking config** (mypy for SAP data contracts)

### DevOps & CI/CD
7. **Gap analysis** (current manual vs. proposed automated pipeline)
8. **Azure Pipelines YAML** (build + test + deploy Python Functions)
9. **Artifact versioning strategy** (semver for SAP integration versions)

### Release & Rollback
10. **Release strategy** (weekly SAP integration releases)
11. **Rollback runbook** (revert SAP data flow disruptions in <5 min)
12. **Hotfix checklist** (urgent SAP fixes)
13. **Post-release validation** (data flow verification steps)

### Azure + Solace Integration
14. **Solace producer/consumer pattern** (SAP event handling)
15. **Solace error handling** (poison pill detection, DLQ processing)
16. **Durable Functions template** (multi-step SAP workflows)
17. **Retry strategy guide** (when to retry SAP vs. queue vs. fail)

### Observability
18. **Application Insights queries** (data flow tracing)
19. **New Relic dashboard config** (SAP latency, throughput monitoring)
20. **Alert rules** (integration health checks)

---

## 🔄 Integration Scenarios (Real Examples)

### Scenario 1: Worker Status Change (Happy Path)
```
1. SAP publishes "Worker Hired" event
2. Solace queues it (guaranteed delivery)
3. Azure Function consumer pulls message
4. Function enriches data (lookup from master data in SAP)
5. Function stores in cache + sends to Power BI
6. Power BI dashboard updates in real-time
7. Application Insights logs entire flow with correlation ID
```

**Training Focus:** Designing for reliability, no data loss, tracing the flow end-to-end.

### Scenario 2: SAP Timeout (Error Case)
```
1. Function calls SAP API (worker data fetch)
2. SAP times out (network blip)
3. In-app exponential backoff retries (2 sec, 4 sec, 8 sec)
4. After 3 retries, still failing → return error to caller
5. Application Insights captures: function name, duration, SAP latency, error type
6. Alert fires: "SAP API latency >5s for 10 minutes"
7. On-call investigates via Application Insights logs (correlation ID)
```

**Training Focus:** Resilient error handling, observability, alerting on SLA violations.

### Scenario 3: Solace Queue Poison Pill
```
1. Malformed message in Solace queue (bad JSON)
2. Function consumer tries to deserialize → exception
3. Solace auto-retry (default: 10 times)
4. After max retries, message moves to DLQ
5. DLQ handler inspects message, logs issue, sends alert
6. Operations team fixes data source, requeues message
```

**Training Focus:** Queue resilience patterns, DLQ handling, manual intervention workflows.

---

## 📅 Post-Training Roadmap for Your Platform

**Week 1:** Git workflow live
- All developers use Trunk-Based Development on GitHub/Azure Repos
- Feature branches auto-validated by pre-commit hooks

**Week 2:** CI/CD pipeline deployed
- Azure Pipelines auto-lint and test on every commit
- Dev environment auto-deploys
- First pull request through pipeline

**Week 3:** QA environment via pipeline
- Functions deploy to QA via pipeline (no manual steps)
- Application Insights + New Relic dashboards active
- Solace integration tested end-to-end

**Week 4:** Production release + hotfix simulation
- Release runbook executed (weekly release to Prod)
- Hotfix scenario practiced (urgent SAP fix → deploy in <30 min)
- Alert rules validated

---

## 🎯 Success Criteria (For Your Platform)

**By End of Day 3, your team should:**
- ✓ Understand Trunk-Based Development + how it works with GitHub/Azure Repos
- ✓ Write resilient Azure Functions that handle Solace timeouts gracefully
- ✓ Design CI/CD pipelines that auto-test SAP integration
- ✓ Plan release strategy for weekly SAP data flow releases
- ✓ Identify when to use Solace queues vs. direct HTTP calls
- ✓ Set up Application Insights + New Relic to trace end-to-end SAP data flow

**Within 30 Days Post-Training:**
- ✓ Week 1: All commits go through new Git workflow
- ✓ Week 2: First feature auto-deployed via pipeline
- ✓ Week 3: SAP integration tested + monitored end-to-end
- ✓ Week 4: Weekly release executed; on-call hotfixes validated

---

## 💡 Architecture-Specific Tips

1. **Correlation IDs are Critical:**
   - Track every request from SAP → Solace → Function → Power BI
   - Include in all logs (Application Insights + New Relic)
   - Enables fast troubleshooting

2. **Solace + Azure Functions Pattern:**
   - Use Managed Identity for auth (not connection strings)
   - Implement exponential backoff for transient failures
   - Use DLQ + alerting for poison pills

3. **SAP Integration Reliability:**
   - Always retry transient errors (timeouts, 502s)
   - Cache frequently accessed master data (avoid repeated SAP calls)
   - Monitor SAP API latency separately from Function latency

4. **Release Safety:**
   - Deploy to QA first, validate data flow via Application Insights
   - Use feature flags to gate new SAP field mappings
   - Always have a rollback plan (revert to previous artifact)

5. **Observability Strategy:**
   - Application Insights for Azure-native tracing (Functions, deployments)
   - New Relic for application-level metrics (business KPIs, integration latency)
   - Alert on both technical (error rate) + business (data freshness) metrics

---

## 📞 Questions for Pre-Training Discovery

When you send the discovery questionnaire to Heineken, add these specific questions:

1. **Solace Setup:**
   - Are Solace queues already deployed in QA/Prod?
   - Who manages Solace? (Infrastructure team? Middleware team?)
   - What retry/DLQ policies are currently configured?

2. **SAP Integration:**
   - What data models are fetched from SAP? (Workers, tasks, locations?)
   - Typical SAP API latency? (ms)
   - Frequency of SAP API calls? (per request or cached?)

3. **Power BI:**
   - How often does Power BI expect updates? (real-time or batch?)
   - What's the SLA for data freshness?
   - Any data quality requirements?

4. **Observability:**
   - Is New Relic already integrated with Functions?
   - Who monitors alert pages?
   - Current MTTR (mean time to recovery) for integration issues?

---

**This training is now tailored to your Connected Worker Platform architecture.** 🎯

When delivering, replace generic "Task Management" examples with real Connected Worker scenarios: Worker data, SAP integration, Solace messaging, Power BI dashboards.

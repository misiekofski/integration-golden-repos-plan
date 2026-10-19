# Retry Strategy Deep-Dive: In-App Backoff vs. Queue-Based DLQ
## Complete Coverage in 3-Day Curriculum

**Learning Objective #2 (Priority 🔴):** "Evaluate and select appropriate Azure integration and messaging patterns to decouple Function Apps, govern APIs, and choose the right retry strategy (in-app exponential backoff loops vs. queue-based dead-lettering / DLQ)."

---

## 📍 WHERE This is Taught in 3-Day Curriculum

### **DAY 3 MORNING (09:15–10:45) – Theory + Comparison**

**Location:** `01-curriculum-3days-revised.md` → Day 3 → "Theory: Azure Integration & Messaging Patterns"

**Exact Topics Covered:**

1. **Current Challenge (Why Retry Strategy Matters)**
   - SAP API timeouts → data loss
   - Solace message failures → inconsistent state
   - No retry logic → unreliable integration

2. **Retry Strategies Comparison Table**

| Strategy | Mechanism | Use Case | Risk | Recovery |
|----------|-----------|----------|------|----------|
| **In-App Exponential Backoff** | Function catches exception, retries with delay | Transient errors (SAP timeout <1 sec) | Blocks function; long retry = slow response | Auto-retry in code |
| **Solace Auto-Retry** | Message Broker retries on consumer exception | Async tasks; fire-and-forget | Max attempts limited (default 10) | Retry built-in |
| **Queue + DLQ** | Failed messages → Dead-Letter Queue | Inspect + manually fix | Requires manual intervention | Manual requeue |
| **Durable Functions Retry** | Built-in retry policy (exponential + jitter) | Orchestrated workflows | Complex code; orchestration overhead | Durable state |

3. **Best Practice Decision Tree**
   - Use in-app backoff for: Quick retries (timeout <1 sec), **synchronous SAP API calls**
   - Use Solace auto-retry for: Async tasks, message ordering, **guaranteed delivery**
   - Use DLQ for: **Poison pills** (malformed SAP data), manual inspection needed
   - Use Durable Functions for: **Multi-step SAP workflows** with approvals

4. **Heineken's Connected Worker Platform Mapping**
   - **Sync SAP API calls** → In-app exponential backoff
   - **Async SAP events via Solace** → Solace auto-retry + DLQ
   - **Multi-step data transformation** → Durable Functions

---

### **DAY 3 AFTERNOON (10:45–12:00) – HANDS-ON LAB 9**

**Location:** `01-curriculum-3days-revised.md` → Day 3 → "Hands-On Lab 9: Solace Producer/Consumer"

**Lab Breaks Into 4 Parts:**

#### **Part A: Producer (15 min)**
- Attendees write a Function that **enqueues a message to Solace**
- Input: HTTP POST with SAP data
- Output: HTTP 202 Accepted + correlation ID
- **Retry focus:** None yet (producer doesn't retry; queues handle that)

#### **Part B: Consumer (20 min)** ⭐ **RETRY STRATEGY #1: In-App Backoff**
- Write a Function triggered by **Solace queue message**
- Processing: Fetch from SAP, transform, persist
- **Error handling:** SAP timeout → in-app exponential backoff
- Code example:
```python
@app.queue_trigger(arg_name="msg", queue_name="sap-events")
def process_sap_event(msg: func.InputStream) -> None:
    event = json.loads(msg.getvalue())
    
    # In-app exponential backoff for SAP API call
    max_retries = 3
    for attempt in range(max_retries):
        try:
            sap_data = SAPService.fetch(event['worker_id'])
            logger.info(f"SAP fetch succeeded on attempt {attempt+1}")
            break
        except SAPTimeoutError as e:
            if attempt < max_retries - 1:
                wait_time = 2 ** attempt  # 1, 2, 4 seconds
                logger.warning(f"SAP timeout, retrying in {wait_time}s...")
                time.sleep(wait_time)
            else:
                logger.error(f"SAP failed after {max_retries} attempts")
                raise  # Let Solace retry the entire message
```

#### **Part C: Simulate Failure** ⭐ **RETRY STRATEGY #2: Queue-Based DLQ**
- Send a **poison pill** (malformed message)
- Consumer tries to parse → exception → **Solace auto-retry**
- After max retries → **message moves to DLQ**
- Write a **DLQ handler**:
```python
@app.queue_trigger(arg_name="msg", queue_name="sap-events-dlq")
def handle_poison_pill(msg: func.InputStream) -> None:
    """
    Handle messages that failed all retries
    DLQ = Dead-Letter Queue (Solace's poison pill container)
    """
    poison_msg = json.loads(msg.getvalue())
    
    # Log for investigation
    logger.error(f"Poison pill in DLQ: {poison_msg}", 
                extra={
                    'message_id': poison_msg.get('id'),
                    'correlation_id': poison_msg.get('correlation_id'),
                    'error': 'Invalid SAP data structure'
                })
    
    # Alert ops team
    AlertService.notify_slack(
        f"DLQ: Malformed SAP message (ID: {poison_msg.get('id')})"
    )
    
    # Store for manual inspection
    StorageService.archive_poison_pill(poison_msg)
```

#### **Part D: Observability (10 min)** ⭐ **MONITORING Retry Behavior**
- Add correlation ID to track retries
- Log each retry attempt with Application Insights
- Query: "Show all retry attempts for correlation_id=xyz"
- New Relic metric: "SAP retry count by worker_id"

---

## 💻 Code Examples (Complete)

### **Strategy #1: In-App Exponential Backoff (Synchronous)**

**When to Use:**
- SAP API call needs response NOW (user waiting)
- Transient error likely (network blip, temporary timeout)
- Small number of retries acceptable (1–3)

**Code:**
```python
from core.retry import exponential_backoff

class SAPService:
    @exponential_backoff(max_retries=3, base_wait=1)
    def fetch_worker(worker_id: str) -> dict:
        """
        Fetch worker data from SAP with automatic retry
        Decorator handles exponential backoff + jitter
        """
        response = requests.get(
            f"https://sap-api.internal/workers/{worker_id}",
            timeout=5,
            headers={'Authorization': f'Bearer {SAP_TOKEN}'}
        )
        response.raise_for_status()
        return response.json()

# Usage in handler:
@bp.function_route(route='workers/{worker_id}')
@handle_errors_and_log
def get_worker(req: func.HttpRequest, worker_id: str) -> func.HttpResponse:
    try:
        worker = SAPService.fetch_worker(worker_id)
        return func.HttpResponse(json.dumps(worker), status_code=200)
    except SAPTimeoutError:
        # After 3 retries failed, return 503 (Service Unavailable)
        return func.HttpResponse(
            json.dumps({'error': 'SAP temporarily unavailable'}),
            status_code=503
        )
```

**Decorator Implementation:**
```python
# core/retry.py
import time
from functools import wraps
import random

def exponential_backoff(max_retries=3, base_wait=1):
    """
    Retry with exponential backoff + jitter
    Avoids thundering herd problem
    """
    def decorator(func):
        @wraps(func)
        def wrapper(*args, **kwargs):
            for attempt in range(max_retries):
                try:
                    return func(*args, **kwargs)
                except Exception as e:
                    if attempt < max_retries - 1:
                        # Exponential backoff: 1s, 2s, 4s + jitter
                        wait_time = base_wait * (2 ** attempt)
                        jitter = random.uniform(0, wait_time * 0.1)
                        total_wait = wait_time + jitter
                        
                        logger.warning(
                            f"Retry {attempt+1}/{max_retries} after {total_wait:.1f}s",
                            extra={'error': str(e)}
                        )
                        time.sleep(total_wait)
                    else:
                        logger.error(f"Failed after {max_retries} retries")
                        raise
        return wrapper
    return decorator
```

---

### **Strategy #2: Queue-Based + DLQ (Asynchronous)**

**When to Use:**
- No immediate response needed (async job)
- Message must not be lost (guaranteed delivery)
- Can tolerate delayed processing (minutes/hours)
- Want to inspect failures manually

**Flow:**
```
Producer: Enqueue SAP event to Solace
  ↓
Solace: Store message (guaranteed)
  ↓
Consumer: Try to process
  ├─ Success: Done
  ├─ Transient error: Solace auto-retry (default: 10x)
  └─ After max retries: Move to DLQ
  
DLQ Handler: Inspect poison pill
  ├─ Fixable: Manual fix + requeue
  └─ Unfixable: Archive for audit trail
```

**Producer Code:**
```python
@bp.function_route(route='workers/events', methods=['POST'])
@handle_errors_and_log
def queue_sap_event(req: func.HttpRequest) -> func.HttpResponse:
    """Queue SAP event asynchronously (no retry in producer)"""
    event_data = WorkerEventRequest(**req.get_json())
    
    # Generate correlation ID for tracing
    correlation_id = str(uuid.uuid4())
    
    # Enqueue to Solace (guaranteed delivery)
    SolaceService.enqueue(
        queue='sap-worker-events',
        message={
            'correlation_id': correlation_id,
            'worker_id': event_data.worker_id,
            'event_type': event_data.event_type,
            'timestamp': datetime.utcnow().isoformat(),
            'data': event_data.dict()
        },
        delivery_guarantee='AT_LEAST_ONCE'  # Solace setting
    )
    
    # Return immediately (202 Accepted)
    return func.HttpResponse(
        json.dumps({'correlation_id': correlation_id}),
        status_code=202
    )
```

**Consumer Code (with Solace Auto-Retry):**
```python
@app.queue_trigger(arg_name="msg", queue_name="sap-worker-events")
@handle_errors_and_log
def consume_sap_event(msg: func.InputStream) -> None:
    """
    Process SAP event from Solace queue
    Solace auto-retries on exception (configurable)
    After max retries → message goes to DLQ
    """
    event = json.loads(msg.getvalue())
    correlation_id = event['correlation_id']
    
    logger.info(f"Processing SAP event", 
               extra={'correlation_id': correlation_id})
    
    try:
        # Step 1: Fetch full context from SAP
        logger.info("Fetching worker from SAP",
                   extra={'correlation_id': correlation_id})
        worker = SAPService.fetch_worker(event['worker_id'])
        
        # Step 2: Transform
        transformed = WorkerTransform.apply(worker, event)
        
        # Step 3: Persist to Power BI data store
        logger.info("Persisting to cache",
                   extra={'correlation_id': correlation_id})
        StorageService.save(transformed)
        
        # Success
        logger.info("Event processed successfully",
                   extra={'correlation_id': correlation_id})
        
    except SAPTimeoutError as e:
        # Transient error → Solace will retry
        logger.error(f"SAP timeout (Solace will retry): {e}",
                    extra={'correlation_id': correlation_id})
        raise  # Trigger Solace retry
    
    except ValueError as e:
        # Permanent error (bad data) → Eventually goes to DLQ
        logger.error(f"Invalid data structure: {e}",
                    extra={'correlation_id': correlation_id})
        raise  # Trigger Solace retry (then DLQ after max retries)
```

**DLQ Handler (Inspect Poison Pills):**
```python
@app.queue_trigger(arg_name="msg", queue_name="sap-worker-events-dlq")
def handle_dlq_message(msg: func.InputStream) -> None:
    """
    Handle messages that failed all Solace retries
    DLQ = Dead-Letter Queue (poison pill container)
    """
    poison_msg = json.loads(msg.getvalue())
    correlation_id = poison_msg.get('correlation_id')
    
    logger.error("Message in DLQ (failed all retries)",
                extra={
                    'correlation_id': correlation_id,
                    'message_id': msg.get_message_id(),
                    'retry_count': msg.get_delivery_attempt_count()
                })
    
    # Categorize the failure
    try:
        # Try to parse and understand why it failed
        event_type = poison_msg.get('event_type')
        
        if event_type not in VALID_EVENT_TYPES:
            failure_reason = f"Invalid event_type: {event_type}"
        elif 'worker_id' not in poison_msg:
            failure_reason = "Missing required field: worker_id"
        else:
            failure_reason = "Unknown (check logs)"
        
        # Alert on-call
        AlertService.notify_slack(
            f"🚨 DLQ Message\n"
            f"Correlation ID: {correlation_id}\n"
            f"Reason: {failure_reason}\n"
            f"Message: {json.dumps(poison_msg)}"
        )
        
        # Store for investigation
        DLQArchive.store(
            correlation_id=correlation_id,
            message=poison_msg,
            failure_reason=failure_reason,
            timestamp=datetime.utcnow()
        )
        
        # Optional: Attempt recovery
        if failure_reason.startswith("Invalid event_type"):
            # Auto-fix: map old event_type to new
            old_type = poison_msg['event_type']
            new_type = EVENT_TYPE_MAPPING.get(old_type)
            if new_type:
                fixed_msg = poison_msg.copy()
                fixed_msg['event_type'] = new_type
                logger.info(f"Auto-fixed event_type: {old_type} → {new_type}")
                # Requeue to main queue
                SolaceService.enqueue(
                    queue='sap-worker-events',
                    message=fixed_msg,
                    delivery_guarantee='AT_LEAST_ONCE'
                )
        
    except Exception as e:
        logger.error(f"Error handling DLQ message: {e}")
        raise
```

---

### **Strategy #3: Durable Functions (Orchestrated Multi-Step)**

**When to Use:**
- Multi-step SAP workflow (fetch → validate → transform → approve → persist)
- Need to wait for human approval
- Want built-in retry + compensation logic

**Code:**
```python
# durable_orchestrator.py
import azure.durable_functions as df

def orchestrator_function(context: df.DurableOrchestrationContext):
    """
    Multi-step SAP worker processing workflow
    Durable Functions handles retry automatically
    """
    worker_id = context.input
    
    try:
        # Step 1: Fetch from SAP (with retry policy)
        worker_data = yield context.call_activity_with_retry(
            'fetch_sap_worker',
            df.RetryOptions(
                first_retry_interval=timedelta(seconds=1),
                max_number_of_attempts=3,
                backoff_coefficient=2.0
            ),
            worker_id
        )
        
        # Step 2: Transform
        transformed = yield context.call_activity(
            'transform_worker_data',
            worker_data
        )
        
        # Step 3: Wait for approval (human-in-the-loop)
        approval = yield context.call_activity(
            'request_manager_approval',
            {'worker_id': worker_id, 'data': transformed}
        )
        
        # Step 4: Persist (with retry)
        result = yield context.call_activity_with_retry(
            'persist_to_powerbi',
            df.RetryOptions(
                first_retry_interval=timedelta(seconds=2),
                max_number_of_attempts=5,
                backoff_coefficient=1.5
            ),
            transformed
        )
        
        return result
        
    except Exception as e:
        # Call compensation activity (undo on failure)
        yield context.call_activity(
            'rollback_changes',
            {'worker_id': worker_id, 'error': str(e)}
        )
        raise

@df.activity_trigger(input_name="worker_id")
def fetch_sap_worker(worker_id: str) -> dict:
    """Activity 1: Fetch from SAP"""
    return SAPService.fetch_worker(worker_id)

@df.activity_trigger(input_name="data")
def transform_worker_data(data: dict) -> dict:
    """Activity 2: Transform"""
    return WorkerTransform.apply(data)

@df.activity_trigger(input_name="request")
def request_manager_approval(request: dict) -> bool:
    """Activity 3: Wait for manager approval (can take minutes/hours)"""
    approval_id = ApprovalService.request(request)
    # Wait for approval (Durable Functions resumes automatically)
    return ApprovalService.wait_for_approval(approval_id, timeout_secs=3600)

@df.activity_trigger(input_name="data")
def persist_to_powerbi(data: dict) -> dict:
    """Activity 4: Persist (with retry policy from orchestrator)"""
    return StorageService.save(data)

@df.activity_trigger(input_name="context")
def rollback_changes(context: dict) -> None:
    """Compensation: Undo on failure"""
    logger.warning(f"Rolling back for worker {context['worker_id']}")
    # Undo logic here
```

---

## 📊 Decision Matrix: Which Retry Strategy?

```
┌─────────────────────────────────────────────────────────────────┐
│ DECISION: Which Retry Strategy for Your Integration?            │
└─────────────────────────────────────────────────────────────────┘

1. User waiting for response? (synchronous)
   YES → In-App Exponential Backoff
        - SAP API call returns quickly
        - 1–3 retries acceptable
        - e.g., GET /workers/{id} endpoint
   
   NO → Continue to #2

2. Message must never be lost?
   YES → Queue-Based (Solace) + DLQ
        - Async job (user not waiting)
        - Guaranteed delivery required
        - Inspect failures later
        - e.g., Enqueue SAP event for processing
   
   NO → Continue to #3

3. Multi-step workflow with approvals?
   YES → Durable Functions
        - 3+ steps with pauses
        - Human approval needed
        - Compensation logic needed
        - e.g., Fetch → Validate → Approve → Persist
   
   NO → Simple HTTP call, no queuing needed
        - No retry
        - Just log errors
```

---

## 🎓 Lab Validation (What Attendees Prove by End of Lab 9)

**Attendees must demonstrate:**

1. ✅ **In-App Backoff Knowledge**
   - Implement exponential backoff for SAP API timeout
   - Show 3 retry attempts with increasing delays
   - Return 503 to caller after max retries

2. ✅ **Queue-Based Retry Knowledge**
   - Enqueue message to Solace (guaranteed delivery)
   - Consumer processes successfully 80% of time
   - Consumer fails, triggers Solace retry
   - Message eventually goes to DLQ after max retries

3. ✅ **DLQ Handling Knowledge**
   - DLQ handler inspects poison pill
   - Logs with correlation ID
   - Alerts ops team
   - Stores for manual investigation

4. ✅ **Observability Knowledge**
   - Every retry logged with correlation ID
   - Application Insights query: "Show retries for correlation_id=xyz"
   - New Relic metric: "Retry count by strategy type"

---

## 📈 Observability: Monitoring Retries

**Application Insights Queries:**

```kusto
# Query 1: Retry attempts over time
customEvents
| where name == "sap_retry_attempt"
| summarize RetryCount=count() by bin(timestamp, 1h), tostring(customDimensions.retry_strategy)
| render timechart

# Query 2: DLQ messages (failures)
customEvents
| where name == "dlq_message_received"
| summarize DLQCount=count() by tostring(customDimensions.failure_reason)
| sort by DLQCount desc

# Query 3: Correlation ID trace (end-to-end)
customEvents
| where customDimensions.correlation_id == "req-12345-abcde"
| order by timestamp asc
| project timestamp, name, customDimensions
```

**New Relic Metrics:**

```
- sap.retry.backoff.attempts (in-app retries)
- solace.retry.count (queue retries)
- dlq.message.count (poison pills)
- retry.success.rate (% that succeed on retry)
```

**Alert Rules:**

```
- IF dlq.message.count > 10 in 5 min → Slack alert
- IF retry.success.rate < 50% → Page on-call
- IF sap.retry.backoff.attempts > 100/hour → Email alert
```

---

## ✅ Post-Lab Deliverables

By end of Lab 9, attendees deliver:

1. **Code samples:**
   - In-app exponential backoff decorator
   - Solace producer (no retry)
   - Solace consumer (with error handling)
   - DLQ handler

2. **Documentation:**
   - "When to use which retry strategy" decision tree
   - "Retry strategy for Connected Worker Platform" (your specific choices)

3. **Configuration:**
   - Solace retry policy (max attempts, backoff)
   - DLQ alarm threshold
   - Application Insights queries
   - New Relic dashboard

---

## 🎯 Success: Team Understands...

**By end of Day 3, your team should:**

✅ Know when to use in-app backoff (sync, user waiting)  
✅ Know when to use queue + DLQ (async, guaranteed delivery)  
✅ Know when to use Durable Functions (multi-step workflows)  
✅ Implement exponential backoff without jitter (simple case)  
✅ Handle poison pills in DLQ  
✅ Monitor retry behavior via Application Insights + New Relic  
✅ Design retry strategy for Connected Worker Platform  

---

## 📞 Pre-Training Questions for Heineken

When you send the discovery questionnaire, ask:

1. **Current Retry Approach:**
   - How do you currently handle SAP API timeouts?
   - Is there a timeout circuit breaker?
   - How many times do you retry?

2. **Solace Configuration:**
   - Is Solace retry policy configured?
   - What's the max retry count?
   - Is DLQ enabled?

3. **Failed Message Handling:**
   - Who monitors DLQ messages?
   - How do you inspect/requeue poison pills?
   - Any manual intervention procedures?

4. **Observability:**
   - Are retries logged anywhere?
   - Can you trace a request end-to-end?
   - Do you have correlation IDs?

---

**This Deep-Dive ensures Retry Strategy (Objective #2) is thoroughly covered across 3 days.** ✅

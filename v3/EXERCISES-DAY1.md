# Day 1 Exercises: Git + Python Architecture
## 4 Hands-On Labs (6 Hours)

**Learning Objectives:**
- Objective #1: Standardize Collaboration (Git)
- Objective #6: Python Code Architecture & API Contracts

---

## LAB 1: Git Workflow Simulation (Current vs. Proposed)
**Duration:** 30 minutes | **Time:** 10:15–10:45

### Objective
Experience the pain of cherry-pick workflow; see why Trunk-Based Development is better.

### Starting Setup (Trainer Provides)
```bash
# Trainer gives attendees a GitHub/Azure Repos link to a pre-made repo
# Repo has these branches:
# - development (current code)
# - test (code waiting to be tested)
# - acceptance (code tested, awaiting release)
# - release (approved for production)
# - main (production)

# Each branch has a sample Connected Worker Platform function
# (fetch worker data from SAP)
```

### PART A: Simulate Current State (Cherry-Pick) – 15 min

**Scenario:** A feature has been developed on `development` branch. Promote it to `test`.

**Attendees Execute:**
```bash
# 1. Clone the repo
git clone <repo-url> cwp-training
cd cwp-training

# 2. View current branches
git branch -a

# 3. Check out development branch, view the commit
git checkout development
git log --oneline | head -5

# Note the commit hash you want to cherry-pick
# e.g., abc1234 "Add worker validation"

# 4. Create a local test branch
git checkout -b test-local origin/test

# 5. Cherry-pick the commit
git cherry-pick abc1234

# 6. PROBLEM: Merge conflicts appear!
# (because development and test have drifted)
# Git shows:
#   CONFLICT (content conflict): handlers/worker_handler.py
#   CONFLICT (content conflict): models/schemas.py

# 7. Attendees must manually resolve conflicts
#    (Edit the conflicted files, choose which version to keep)

# 8. Complete the cherry-pick
git add -A
git cherry-pick --continue

# 9. Push to remote (simulated)
git push origin test-local

# REFLECTION: "That took 5 minutes for one commit. Imagine 10 commits..."
```

**Questions Posed:**
- "What if we cherry-picked the same commit twice by mistake?"
- "How do you know which commits are in which environment?"
- "How long did conflict resolution take?"

---

### PART B: Simulate Proposed State (Trunk-Based) – 15 min

**Scenario:** Same feature. Now promote using Trunk-Based Development (rebase + merge).

**Attendees Execute:**
```bash
# 1. Start fresh
git checkout main
git pull origin main

# 2. Create a feature branch (short-lived)
git checkout -b md/feature/worker-validation

# 3. Make a change (simulated by trainer-provided file)
# File: handlers/worker_handler.py
#   - Add validation decorator
#   - Update docstring
cat << 'EOF' > handlers/worker_handler.py
# handlers/worker_handler.py
import azure.functions as func
from models.schemas import WorkerRequest
from core.validation import validate_request

@bp.function_route(route='workers', methods=['POST'])
@validate_request(WorkerRequest)
def create_worker(req: func.HttpRequest) -> func.HttpResponse:
    """Create new worker with validation"""
    data = WorkerRequest(**req.get_json())
    # ... implementation
    return func.HttpResponse("Created", status_code=201)
EOF

# 4. Commit the change
git add handlers/worker_handler.py
git commit -m "[FEATURE] Add worker request validation"

# 5. Rebase onto main (pull latest)
git fetch origin main
git rebase origin/main

# Note: Fewer conflicts because main has fewer changes

# 6. Merge to main (fast-forward)
git checkout main
git pull origin main
git merge --ff-only md/feature/worker-validation

# 7. Push
git push origin main

# RESULT: Linear history, clean git log, no messy conflicts
git log --oneline | head -10
```

**Questions Posed:**
- "Notice how the history is linear?"
- "How many commits to move code to production? Just one push!"
- "Could we do this multiple times per day?"

---

### Deliverable
**Attendees discuss:**
- What went wrong with cherry-pick?
- Why is Trunk-Based Development better?
- Can we use Trunk-Based Development even with a release calendar?

**Team consensus:** Document chosen branching strategy (1 page).

---

## LAB 2: Git Practice + Automated Release Notes
**Duration:** 90 minutes | **Time:** 11:00–12:30

### Objective
Practice new workflow; auto-generate release notes from commits.

### PART A: Practice New Workflow – 45 min

**Scenario:** Three attendees work on Connected Worker Platform features in parallel.

**Setup (Trainer):**
```bash
# Trainer creates a shared repo with:
# - main branch (production code)
# - 3 empty feature branches ready for coding
```

**Attendee 1: Worker Validation Feature**
```bash
git checkout -b jd/feature/worker-validation
# (Or use pre-made branch)

# Add code
cat << 'EOF' > handlers/worker_handler.py
# Add validation
EOF

git add handlers/worker_handler.py
git commit -m "[FEATURE] Add worker validation with Pydantic"
git push origin jd/feature/worker-validation

# Create PR (simulate review)
echo "PR created: 'Add worker validation'"
```

**Attendee 2: Error Handling Feature**
```bash
git checkout -b sk/feature/error-handling

cat << 'EOF' > core/exception_handler.py
# Add centralized exception handler
EOF

git add core/exception_handler.py
git commit -m "[FEATURE] Centralized exception handling decorator"
git push origin sk/feature/error-handling
```

**Attendee 3: Logging Feature**
```bash
git checkout -b md/feature/structured-logging

cat << 'EOF' > core/logging.py
# Add JSON logging
EOF

git add core/logging.py
git commit -m "[FEATURE] Structured JSON logging with correlation ID"
git push origin md/feature/structured-logging
```

**Merge All to Main (Simulated):**
```bash
# Trainer or attendees merge all 3 PRs to main in sequence
git checkout main
git pull origin main

# Merge PR #1
git merge --ff-only jd/feature/worker-validation
git push origin main

# Merge PR #2
git merge --ff-only sk/feature/error-handling
git push origin main

# Merge PR #3
git merge --ff-only md/feature/structured-logging
git push origin main

# View clean history
git log --oneline | head -10
# Output:
# abc3def [FEATURE] Structured JSON logging with correlation ID
# abc2def [FEATURE] Centralized exception handling decorator
# abc1def [FEATURE] Add worker validation with Pydantic
# main-prev Previous main code
```

---

### PART B: Automated Release Notes – 45 min

**Problem:** Currently release notes are written manually in Confluence (fragile, outdated).

**Solution:** Auto-generate from commit messages.

**Attendees Write a Python Script:**

```python
# scripts/generate_release_notes.py
import subprocess
import json
from datetime import datetime

def get_commits_between_tags(tag1, tag2):
    """Get all commits between two git tags"""
    result = subprocess.run(
        ['git', 'log', f'{tag1}..{tag2}', '--pretty=format:%H|%s|%b'],
        capture_output=True,
        text=True
    )
    return result.stdout.strip().split('\n')

def parse_commit_message(message):
    """Extract type and description from commit"""
    # Expected format: [FEATURE] Description
    # or: [FIX] Description
    if message.startswith('['):
        parts = message.split('] ', 1)
        commit_type = parts[0][1:]  # Remove leading '['
        description = parts[1] if len(parts) > 1 else ''
        return commit_type, description
    return 'OTHER', message

def generate_markdown(commits):
    """Create markdown release notes"""
    grouped = {'FEATURE': [], 'FIX': [], 'OTHER': []}
    
    for commit in commits:
        if not commit.strip():
            continue
        
        hash, message, body = commit.split('|')
        commit_type, description = parse_commit_message(message)
        
        if commit_type not in grouped:
            commit_type = 'OTHER'
        
        grouped[commit_type].append(f"- {description} ({hash[:7]})")
    
    md = f"# Release Notes\n\n"
    md += f"Generated: {datetime.now().isoformat()}\n\n"
    
    for section in ['FEATURE', 'FIX', 'OTHER']:
        if grouped[section]:
            md += f"## {section}s\n\n"
            for item in grouped[section]:
                md += item + "\n"
            md += "\n"
    
    return md

if __name__ == '__main__':
    # Get tags
    prev_tag = 'v1.0.0'  # Last release
    current_tag = 'v1.1.0'  # New release
    
    commits = get_commits_between_tags(prev_tag, current_tag)
    markdown = generate_markdown(commits)
    
    # Save to file
    with open('RELEASE_NOTES.md', 'w') as f:
        f.write(markdown)
    
    print("✅ Release notes generated!")
    print(markdown)
```

**Attendees Execute:**

```bash
# 1. Tag the current commits
git tag v1.1.0
git tag v1.0.0 <old-commit-hash>

# 2. Run the script
python scripts/generate_release_notes.py

# 3. View generated release notes
cat RELEASE_NOTES.md

# Output:
# # Release Notes
# 
# Generated: 2025-03-15T14:30:22.123456
# 
# ## FEATUREs
# 
# - Add worker validation with Pydantic (abc1def)
# - Centralized exception handling decorator (abc2def)
# - Structured JSON logging with correlation ID (abc3def)
```

**Key Learning:** "From now on, release notes auto-generate. No manual Confluence updates."

---

### Deliverable
1. **Git strategy document** (branching model, naming conventions, merge rules)
   - Example:
     ```
     Branching Model: Trunk-Based Development
     - Main branch: production code (protected)
     - Feature branches: {initials}/{type}/{description}
       - Types: feature, fix, chore, docs
       - Lifetime: 1-3 days max
     - Merge strategy: Rebase + fast-forward (linear history)
     - Release: Tag on main (v1.2.3)
     ```

2. **Release notes generator script** (commit to repo)
   - Ready to use for next release

---

## LAB 3: Python Code Refactor
**Duration:** 45 minutes | **Time:** 14:15–15:00

### Objective
Refactor messy Function handler into clean Blueprint + Service + DTO pattern.

### Starting Code (Messy – Trainer Provides)

```python
# handlers/worker_handler_BEFORE.py (80 lines, anti-patterns)
import azure.functions as func
import json
import requests
from azure.identity import DefaultAzureCredential

# Global state (bad!)
sap_client = None

def init_sap():
    global sap_client
    # Hardcoded credentials (SECURITY RISK!)
    sap_client = requests.Session()
    sap_client.headers['Authorization'] = 'Bearer hardcoded-token-xyz'

def get_worker(req: func.HttpRequest) -> func.HttpResponse:
    """Get worker – no validation, no error handling"""
    try:
        worker_id = req.params.get('worker_id')
        # No validation – crashes if missing
        
        # Call SAP API (no timeout, no retry)
        response = sap_client.get(f"https://sap/workers/{worker_id}")
        
        # No error checking
        data = response.json()
        
        # Return response (no standardized format)
        return func.HttpResponse(json.dumps(data), status_code=200)
    
    except Exception as e:
        # Bad: returns stack trace to client
        return func.HttpResponse(str(e), status_code=500)

def create_worker(req: func.HttpRequest) -> func.HttpResponse:
    """Create worker – no input validation"""
    try:
        body = req.get_json()
        
        # No validation – assumes data is correct
        worker_id = body['worker_id']
        name = body['name']
        
        # No logging
        response = sap_client.post(
            "https://sap/workers",
            json=body
        )
        
        return func.HttpResponse(json.dumps(response.json()), status_code=201)
    
    except Exception as e:
        return func.HttpResponse(str(e), status_code=500)

# Register routes
app = func.FunctionApp()
app.route(route='workers', methods=['GET'])(get_worker)
app.route(route='workers', methods=['POST'])(create_worker)
```

### Target Code (Clean – Attendees Refactor To)

```python
# function_app.py (Main entry point)
import azure.functions as func
from handlers import workers_bp

app = func.FunctionApp()
app.register_azure_functions(workers_bp)

# handlers/workers_handler.py (Blueprint, 10 lines)
import azure.functions as func
from services.worker_service import WorkerService
from models.schemas import CreateWorkerRequest
from core.logging import handle_errors_and_log

workers_bp = func.Blueprint()
worker_service = WorkerService()

@workers_bp.function_route(route='workers/{worker_id}', methods=['GET'])
@handle_errors_and_log
def get_worker(req: func.HttpRequest, worker_id: str) -> func.HttpResponse:
    """Fetch worker by ID"""
    worker = worker_service.get_worker(worker_id)
    if not worker:
        return func.HttpResponse(
            json.dumps({'error': 'Worker not found'}),
            status_code=404
        )
    return func.HttpResponse(json.dumps(worker), status_code=200)

@workers_bp.function_route(route='workers', methods=['POST'])
@handle_errors_and_log
def create_worker(req: func.HttpRequest) -> func.HttpResponse:
    """Create new worker with validation"""
    payload = CreateWorkerRequest(**req.get_json())
    worker = worker_service.create_worker(payload)
    return func.HttpResponse(json.dumps(worker), status_code=201)

# services/worker_service.py (Business logic, 40 lines)
import logging
from models.schemas import CreateWorkerRequest, WorkerResponse
from integrations.sap_client import SAPClient

logger = logging.getLogger(__name__)

class WorkerService:
    def __init__(self):
        self.sap = SAPClient()  # Dependency injection, not global state
    
    def get_worker(self, worker_id: str) -> dict:
        """Fetch worker from SAP with logging"""
        logger.info(f"Fetching worker {worker_id}")
        
        try:
            worker = self.sap.fetch_worker(worker_id)
            logger.info(f"Worker {worker_id} fetched", extra={'duration_ms': 123})
            return worker
        except Exception as e:
            logger.error(f"Failed to fetch worker: {e}", exc_info=True)
            raise
    
    def create_worker(self, request: CreateWorkerRequest) -> WorkerResponse:
        """Create new worker with validation"""
        logger.info(f"Creating worker: {request.name}")
        
        # Validation already done by Pydantic
        worker = self.sap.create_worker(request.dict())
        
        logger.info(f"Worker created: {worker['id']}")
        return WorkerResponse(**worker)

# models/schemas.py (Pydantic DTOs, 20 lines)
from pydantic import BaseModel, Field, EmailStr

class CreateWorkerRequest(BaseModel):
    """Incoming request validation"""
    worker_id: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=255)
    email: EmailStr
    department: str = Field(default="General")

class WorkerResponse(BaseModel):
    """Outgoing response contract"""
    worker_id: str
    name: str
    email: str
    department: str
    created_at: str

# core/logging.py (Exception handler, 10 lines)
import functools
import logging
import json
from uuid import uuid4

logger = logging.getLogger(__name__)

def handle_errors_and_log(func):
    """Decorator: centralized error handling + logging"""
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        correlation_id = str(uuid4())
        try:
            result = func(*args, **kwargs)
            logger.info(f"{func.__name__} succeeded", 
                       extra={'correlation_id': correlation_id})
            return result
        except Exception as e:
            logger.error(f"{func.__name__} failed: {e}",
                        extra={'correlation_id': correlation_id},
                        exc_info=True)
            # Return generic error (never expose stack trace)
            return func.HttpResponse(
                json.dumps({'error': 'Internal server error', 
                           'trace_id': correlation_id}),
                status_code=500
            )
    return wrapper
```

### Attendees Execute

**Step 1: Read the messy code (5 min)**
```bash
cat handlers/worker_handler_BEFORE.py
# Identify problems:
# - Global state (sap_client)
# - Hardcoded credentials
# - No validation
# - No error handling
# - No logging
# - Monolithic (80 lines)
```

**Step 2: Create new structure (15 min)**
```bash
# Create directories
mkdir -p handlers services models core integrations

# Create empty files (attendees will fill them)
touch function_app.py
touch handlers/workers_handler.py
touch services/worker_service.py
touch models/schemas.py
touch core/logging.py
touch integrations/sap_client.py
```

**Step 3: Refactor (20 min)**
- Split into handlers, services, models
- Add Pydantic validation
- Add exception handler decorator
- Add logging
- Remove global state

**Step 4: Code review (5 min)**
- Pair with another attendee
- Review each file
- Check for:
  - Secrets in code? NO
  - Global state? NO
  - Validation? YES
  - Error handling? YES
  - Logging? YES

---

### Deliverable
1. **Refactored code** (4 files: handler, service, models, logging)
2. **Code review checklist** (what to look for)
3. **Python handler template** (copy-paste for future Functions)

---

## LAB 4: Global Exception Handling + Logging
**Duration:** 75 minutes | **Time:** 15:15–16:30

### Objective
Implement production-ready exception handler + structured JSON logging.

### Starting Point
Attendees have refactored code from Lab 3. Now add logging.

### PART A: Theory (10 min)

**Common Mistakes:**
```python
# ❌ Bad: Swallows exception
try:
    sap_data = sap_client.fetch()
except:
    pass  # Silent failure!

# ❌ Bad: Logs without context
logger.error("Error occurred")  # What error? Where? Why?

# ❌ Bad: Returns stack trace to client
except Exception as e:
    return func.HttpResponse(str(e), 500)  # Leaks internals
```

**Best Practice:**
```python
# ✅ Good: Log with context, return generic error
try:
    sap_data = sap_client.fetch(worker_id, timeout=5)
except SAPTimeoutError as e:
    logger.error(
        "SAP fetch timeout",
        extra={
            'correlation_id': correlation_id,
            'worker_id': worker_id,
            'timeout_seconds': 5
        },
        exc_info=True
    )
    return error_response("Service temporarily unavailable", 503)
```

---

### PART B: Implement Decorator (30 min)

**Attendees Write:**

```python
# core/logging.py
import functools
import logging
import json
import time
from uuid import uuid4
from typing import Callable

logger = logging.getLogger(__name__)

def handle_errors_and_log(func: Callable):
    """
    Decorator: automatic error handling + structured logging
    - Capture function name, inputs, execution time
    - Log all exceptions with context
    - Return consistent error response
    """
    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        correlation_id = kwargs.get('correlation_id') or str(uuid4())
        start_time = time.time()
        
        try:
            result = func(*args, **kwargs)
            
            duration_ms = (time.time() - start_time) * 1000
            logger.info(
                f"Success: {func.__name__}",
                extra={
                    'correlation_id': correlation_id,
                    'function_name': func.__name__,
                    'duration_ms': int(duration_ms),
                    'status': 'success'
                }
            )
            return result
        
        except ValueError as e:
            # Client error (bad input)
            logger.warning(
                f"Client error: {str(e)}",
                extra={
                    'correlation_id': correlation_id,
                    'function_name': func.__name__,
                    'error_type': type(e).__name__,
                    'error_message': str(e)
                }
            )
            return error_response("Invalid request", 400)
        
        except TimeoutError as e:
            # Transient error (retry-able)
            logger.error(
                f"Timeout: {str(e)}",
                extra={
                    'correlation_id': correlation_id,
                    'function_name': func.__name__,
                    'error_type': 'TimeoutError'
                },
                exc_info=True
            )
            return error_response("Service unavailable", 503)
        
        except Exception as e:
            # Unexpected error
            logger.error(
                f"Unexpected error: {str(e)}",
                extra={
                    'correlation_id': correlation_id,
                    'function_name': func.__name__,
                    'error_type': type(e).__name__
                },
                exc_info=True  # Include full stack trace in logs
            )
            return error_response("Internal error", 500)
    
    return wrapper

def error_response(message: str, status_code: int):
    """Return consistent error response (never expose internals)"""
    return func.HttpResponse(
        json.dumps({'error': message}),
        status_code=status_code
    )

def configure_logging():
    """Set up structured JSON logging"""
    logger = logging.getLogger()
    handler = logging.StreamHandler()
    
    # JSON formatter
    class JSONFormatter(logging.Formatter):
        def format(self, record):
            log_data = {
                'timestamp': self.formatTime(record),
                'level': record.levelname,
                'message': record.getMessage(),
                'function': record.name
            }
            # Add extra fields
            if hasattr(record, 'correlation_id'):
                log_data['correlation_id'] = record.correlation_id
            if hasattr(record, 'function_name'):
                log_data['function_name'] = record.function_name
            
            return json.dumps(log_data)
    
    handler.setFormatter(JSONFormatter())
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
```

---

### PART C: Use the Decorator (20 min)

**Attendees Apply Decorator:**

```python
# handlers/workers_handler.py

from core.logging import handle_errors_and_log, configure_logging
from core.retry import exponential_backoff

# Configure logging once on startup
configure_logging()

@workers_bp.function_route(route='workers/{worker_id}', methods=['GET'])
@handle_errors_and_log  # ← Decorator handles errors + logging
def get_worker(req: func.HttpRequest, worker_id: str) -> func.HttpResponse:
    """
    When this function runs:
    - Decorator auto-logs start (with correlation ID)
    - Any exception caught + logged (with context)
    - Consistent error response returned
    - Duration logged
    """
    worker = worker_service.get_worker(worker_id)
    return func.HttpResponse(json.dumps(worker), status_code=200)
```

**Test the Logging:**

```bash
# Simulate function call
python -c "
from handlers.workers_handler import get_worker
from unittest.mock import Mock

# Mock request
req = Mock()
req.params = {'worker_id': 'W123'}

# Call function
result = get_worker(req, 'W123')

# View logs (should be JSON)
# Output:
# {
#   'timestamp': '2025-03-15 14:30:22',
#   'level': 'INFO',
#   'message': 'Success: get_worker',
#   'correlation_id': 'abc-def-123',
#   'function_name': 'get_worker',
#   'duration_ms': 145
# }
"
```

---

### PART D: Observability (15 min)

**Configure Application Insights:**

```python
# core/app_insights.py
from azure.monitor.opentelemetry import configure_azure_monitor

# Run once on Function App startup
configure_azure_monitor()

# Now all logging automatically sends to Application Insights
# Structured fields queryable: correlation_id, function_name, etc.
```

**Attendees Write Queries:**

```kusto
# Query 1: Errors for a correlation ID
customEvents
| where customDimensions.correlation_id == "abc-def-123"
| where level == "ERROR"

# Query 2: Function latency
customEvents
| where customDimensions.function_name == "get_worker"
| summarize P95=percentile(duration_ms, 95)

# Query 3: Error rate by function
customEvents
| where level == "ERROR"
| summarize ErrorCount=count() by tostring(customDimensions.function_name)
```

---

### Deliverable
1. **Exception handler decorator** (production-ready, copy-paste)
2. **Logging configuration** (JSON format for Application Insights)
3. **Application Insights queries** (troubleshooting templates)
4. **Team agreement:** "All Functions must use @handle_errors_and_log decorator"

---

## Day 1 Summary

| Lab | Time | Objective | Deliverable |
|-----|------|-----------|-------------|
| 1 | 30 min | Git workflow simulation | Branching strategy decision |
| 2 | 90 min | Git practice + release notes | Release notes script |
| 3 | 45 min | Python code refactor | Handler template |
| 4 | 75 min | Exception handling + logging | Logging decorator |

**Total:** 240 minutes = 4 hours hands-on + 1 hour breaks + lunch

**End-of-Day Deliverables:**
1. ✅ Git strategy document
2. ✅ Release notes generator script
3. ✅ Python handler template (Blueprint + Service + DTO)
4. ✅ Exception handler decorator
5. ✅ Logging configuration
6. ✅ Application Insights queries

**Success Criteria:** Attendees can write a clean Azure Function with validation, error handling, and observability.

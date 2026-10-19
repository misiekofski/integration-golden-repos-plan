"""Azure Functions host entry point (decision D2).

D2 chose **Azure Functions** over Container Apps. The consequence for a design-first
REST API is this file and nothing else: the FastAPI application is unchanged, and
``AsgiFunctionApp`` hands it every request through a single catch-all route.

What that buys, and what it costs, is recorded in ``docs/adr/0001-compute-target.md``.
The short version:

* **Buys**: consumption billing, no cluster, the same deployment story as the ETL
  repo's blob-triggered ingest, and a smaller surface for a team that is not going
  to run Kubernetes.
* **Costs**: cold starts (mitigated by a Premium plan or an always-ready instance in
  prod), a 230-second request ceiling -- which is why the export endpoint is
  asynchronous rather than merely slow -- and a host that owns the HTTP server, so
  uvicorn tuning does not apply.

``AuthLevel.ANONYMOUS`` is deliberate and is **not** "no auth": function keys are a
shared secret in a query string, which is a worse credential than the Entra ID
bearer token the application already validates on every route. Letting the platform
gate on a key as well would mean two authorisation systems, one of which nobody
rotates. Auth lives in :mod:`orders_api.security`, and ``/health`` stays reachable
for the platform probe.
"""

from __future__ import annotations

import azure.functions as func

from orders_api.main import create_app

# Built once per worker, at import, so the cost is paid on cold start rather than
# on the first unlucky request. A misconfigured environment fails here, loudly,
# and the host reports the worker as unhealthy instead of serving 500s.
app = func.AsgiFunctionApp(app=create_app(), http_auth_level=func.AuthLevel.ANONYMOUS)

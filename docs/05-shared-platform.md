# Repo 0 — `integration-platform` (shared)

The fourth repo, built first in substance even though it is extracted rather than designed
up front. It holds everything the three golden repos would otherwise copy.

**Estimated effort: 28h**, of which perhaps 18h is work you would do anyway inside the REST
repo. The genuine marginal cost of *extracting* it is around 10–12h.

---

## Why this exists

Without it, the three templates contain three copies of auth, logging, tracing, correlation
IDs, the error taxonomy, the CI pipeline, and the Terraform modules. Those copies are
identical on day one and divergent by the end of the first quarter, at which point there is
no standard — only three repos that used to agree.

It also changes what a fix costs. A JWT validation bug, a new required log field, a
Terraform provider upgrade: one PR and a version bump, rather than three PRs across three
repos owned by three teams.

---

## Contents

```
integration-platform/
├── packages/integration_platform/        # the Python package
│   ├── observability/
│   │   ├── logging.py                    # structlog config, JSON renderer, base fields
│   │   ├── tracing.py                    # OTel setup, exporters, resource attributes
│   │   ├── correlation.py                # contextvar, ASGI middleware, W3C propagation
│   │   └── carriers.py                   # inject/extract traceparent into blob metadata,
│   │                                     #   Service Bus properties, Dagster run tags
│   ├── security/
│   │   ├── jwt.py                        # JWKS cache, iss/aud/exp, clock skew
│   │   ├── scopes.py                     # scope + role enforcement helpers
│   │   └── credentials.py                # DefaultAzureCredential + Key Vault config source
│   ├── errors/
│   │   ├── codes.py                      # the shared error-code enum (~15 values)
│   │   ├── problem.py                    # RFC 9457 model + FastAPI handlers
│   │   └── graphql.py                    # the same codes in extensions
│   ├── http/
│   │   ├── client.py                     # httpx client: retries, backoff+jitter, timeouts,
│   │   │                                 #   circuit breaker, trace propagation
│   │   └── pagination.py                 # cursor helpers shared by REST and GraphQL
│   └── config.py                         # pydantic-settings base, env + Key Vault layering
├── .github/workflows/
│   ├── python-service.yaml               # reusable: lint → test → contract → build → deploy
│   ├── terraform.yaml                    # reusable: fmt/validate/plan/apply via OIDC
│   └── data-pipeline.yaml                # reusable: contract checks + smoke run
├── terraform/modules/
│   ├── container-app-service/            # ACA app + identity + RBAC + ingress + scaling
│   ├── observability/                    # Log Analytics, App Insights, dashboard, alerts
│   ├── data-platform/                    # ADLS Gen2 with bronze/silver/gold, lifecycle rules
│   └── api-security/                     # Entra app registrations, scopes, Key Vault
├── spectral/dbb.yaml                     # the REST style guide, as a lint ruleset
├── graphql-lint/.graphql-schema-linterrc
└── templates/                            # PR template, CODEOWNERS, ADR template, runbook skeleton
```

---

## How the golden repos consume it

- **Python package** published to an Azure Artifacts feed (or GitHub Packages), pinned by
  version in each `pyproject.toml`. Not a git submodule — submodules are a reliable way to
  make a template repo unpleasant to use.
- **CI**: each repo's `ci.yaml` is ~10 lines calling `workflow_call` with inputs. This is what
  makes the gates survive: a team cannot accidentally delete the breaking-change check while
  "simplifying the pipeline", because it is not in their repo.
- **Terraform**: modules referenced by git tag.

The package must stay genuinely thin. If `integration_platform` starts containing domain
logic or opinions about *what* a service does, it becomes a framework, teams start fighting
it, and they fork. Keep it to the cross-cutting concerns listed above.

---

## Fallback if D5 is "no"

Vendor the same code into `src/<pkg>/platform/` in each repo, generated from one source by a
script, with a CI job that fails if the vendored copy has drifted. It works, it is cheaper by
~10h, and it will be abandoned within a year — but it is strictly better than three
hand-maintained copies and keeps the option open to extract later.

---

## Build-order consequence

Build the REST repo first with the cross-cutting code inline. The moment it works end to end,
**extract before starting GraphQL**. Extracting after all three exist costs roughly double and
is the most likely place for this plan to slip.

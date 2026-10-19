# Orders API — `golden-rest-python`

Design-first REST API for customers, products and orders, on Azure Functions. It is
the reference implementation for the DBB integration standard and the starting point
for new REST integrations: contracts, auth, observability, CI gates and IaC are
already wired, so a new project is compliant on day zero.

**It is not** a business service. The domain is deliberately small and shared with
the GraphQL and ETL repos so that one domain is learned once and seen three ways.
Take the plumbing; replace the domain.

> Sections 2 (Quickstart) and 5 (Running tests) are executed weekly on a clean
> Ubuntu **and Windows** runner by [`readme-quickstart.yaml`](../../.github/workflows/readme-quickstart.yaml).
> A README that has silently stopped working is worse than no README.

---

## 2. Quickstart

Under five minutes from a clean clone. The only hard requirement is
[`uv`](https://docs.astral.sh/uv/) — it fetches Python 3.12 itself.

**Windows** (what the team uses):

```powershell
git clone <this repo> ; cd integration-golden-repos-plan\repos\golden-rest-python
.\scripts\bootstrap.ps1
```

**macOS / Linux:**

```bash
git clone <this repo> && cd integration-golden-repos-plan/repos/golden-rest-python
./scripts/bootstrap.sh
```

The bootstrap installs dependencies, writes `.env`, starts Postgres, Azurite, the
local JWT issuer and an OTel Collector, and then proves it worked by running the
tests and minting a token.

Then, from the **monorepo root**:

```bash
make dev            # Windows: .\make.ps1 dev
```

Call it:

```bash
TOKEN=$(make token)         # Windows: $t = .\make.ps1 token

curl -sS localhost:8000/v1/customers -H "Authorization: Bearer $TOKEN" | jq
curl -sS -X POST localhost:8000/v1/customers \
  -H "Authorization: Bearer $TOKEN" -H 'content-type: application/json' \
  -d '{"email":"ada@example.com","displayName":"Ada Lovelace"}' | jq
```

Interactive docs: <http://localhost:8000/docs>.

**No Docker?** `make dev-nodb` runs against in-memory repositories with auth off.
Everything works except persistence. This exists because a participant whose Docker
Desktop will not start at 09:05 on day one should not be blocked.

---

## 3. Architecture

Full version, with diagrams: [`docs/architecture.md`](docs/architecture.md).

- **FastAPI on the Azure Functions host** ([ADR 0001](docs/adr/0001-compute-target.md)).
  `create_app()` returns a plain ASGI app; the Functions host, uvicorn and the tests
  all serve the same object.
- **Layers in one direction.** `api/` → `domain/` + repository protocols.
  `domain/` imports no framework. `repositories/` is the only place SQL lives.
- **No passwords anywhere.** Managed identity to Postgres and Key Vault; OIDC
  federation from GitHub to Azure.
- **One error shape.** RFC 9457 Problem Details with a stable `code` and the
  correlation ID, on every 4xx and 5xx without exception.
- **One trace, end to end.** W3C `traceparent` plus `X-Correlation-Id`, propagated
  into outbound webhooks — the mechanism Module 3 reuses for the ETL hop.

---

## 4. The contract

[`contracts/openapi.yaml`](contracts/openapi.yaml) is **generated from the code and
committed**. It is the reviewed artifact: a PR that changes behaviour without
changing it is wrong, and a PR that changes it shows the reviewer precisely what
consumers will see.

To change it, change the code and then:

```bash
make contract       # regenerates the contract, the schema, and checks the register
```

**What will fail in CI if you do not:**

| Gate | Fails when |
|---|---|
| 4 · freshness | The committed contract differs from what the code generates |
| 5 · spectral | The contract breaks the [shared DBB style guide](../../spectral/dbb.yaml) |
| 6 · oasdiff | The change breaks existing consumers, without the `breaking-change-approved` label |
| 6a · deprecations | An operation is deprecated with no entry in [`contracts/deprecations.yaml`](contracts/deprecations.yaml), or one has passed its sunset date |
| 8 · schemathesis | The service does something the contract does not describe |

Gate 6a is the one worth understanding: deprecation is enforced as a build gate
rather than asserted as policy. [ADR 0005](docs/adr/0005-deprecation-as-a-build-gate.md)
explains why, and it is about fifty lines of code.

---

## 5. Running tests

```bash
make test               # unit — milliseconds, no Docker
make test-integration   # integration — real Postgres via testcontainers
make test-contract      # contract — schemathesis against the committed spec
make check              # everything CI checks, in CI's order
```

| Suite | What it is for |
|---|---|
| `tests/unit` | The domain rules, and the real routers against in-memory repositories. Fast enough to run on every save, which is the only reason anyone runs tests at all. |
| `tests/integration` | The *same behavioural assertions* against real Postgres. The duplication is the mechanism: it is what proves the in-memory doubles are faithful, and it catches what only a database has — unique indexes, row-value comparison, rollback, `NUMERIC`. |
| `tests/contract` | Schemathesis generates requests from the committed contract. It finds what nobody writes by hand — it is how the `Allow`-header bug in `api/methods.py` was found. |

---

## 6. Deploying

**What Terraform creates** ([`infra/`](infra/)): resource group, Function App +
plan, Postgres Flexible Server (Entra auth, no password), Key Vault, Log Analytics +
Application Insights, a user-assigned managed identity with least-privilege roles,
and — as code — the dashboard and two alert rules.

**What CI does**: on a push to `main`, after every gate passes, `terraform apply`,
publish the Function App, smoke-test `/health` with retries, and publish the
contract as an artifact. Authentication is OIDC federation; there is no service
principal secret in any repository secret.

**How to roll back**: find the Actions run for the last good commit and re-run its
deploy job. Images are tagged by SHA and deploys are by digest, so this is exact.
**If the rollback crosses a database migration, read it first** — code rolls back, a
dropped column does not. See [`docs/runbook.md`](docs/runbook.md#rolling-back).

---

## 7. Observability

- **Logs**: structured JSON (structlog) → Application Insights. Every line carries
  `service`, `env`, `correlation_id`, `trace_id`, `span_id`, and `code` on errors.
- **Traces**: OpenTelemetry → OTLP → Collector → App Insights. Locally, the
  Collector in `compose.yaml` prints them.
- **Dashboard**: created by [`infra/monitoring.tf`](infra/monitoring.tf) — traffic,
  errors, latency percentiles, slowest operations, recent failures with their
  correlation IDs.
- **Alerts**: two, deliberately. 5xx rate above 1%, and p95 above 500ms. A long list
  of alerts nobody acts on trains people to ignore the channel.

To investigate anything, start with the correlation ID from the failing response —
the first query in [`docs/runbook.md`](docs/runbook.md) takes it and returns the
whole request.

---

## 8. Ownership

| | |
|---|---|
| **Team** | Integration Platform (`@dbb/integration-platform`) |
| **On-call** | `#integration-platform-oncall` |
| **SLA** | 99.5% monthly availability; p95 < 500ms |
| **Runbook** | [`docs/runbook.md`](docs/runbook.md) |
| **Security contact** | `@dbb/platform-security` — **immediately** for a suspected leak or auth bypass |

The SLO appears in three places on purpose: the alert, `infra/variables.tf`, and the
k6 script in [`load/`](load/orders.js). Three numbers, one SLO; if they drift, the
one people will believe is the alert.

---

## 9. How to use this as a template

### Find and replace

| Find | Replace with |
|---|---|
| `orders_api` | your package name (directory, imports, `pyproject.toml`) |
| `orders-api` | your service name (`config.py`, Terraform, workflows) |
| `ordersapi` | your Terraform `name_prefix` |
| `api://orders` | your API app registration's Application ID URI |
| `Orders.Read` / `Orders.Write` | your scopes |
| `https://errors.dbb.example/integration` | your error documentation base URI |
| `@dbb/...` | your GitHub teams, in `.github/CODEOWNERS` |

### Delete

- `src/orders_api/domain/models.py` and `schemas/` — the sample domain.
- `api/v1/{customers,products,orders}.py` — the sample routers.
- `api/v2/` — unless you want the versioning story, which is worth keeping.
- The tests for all of the above.
- `contracts/deprecations.yaml`'s single entry.

### Keep, and do not weaken

`errors.py` · `observability.py` · `security.py` · `deprecation.py` ·
`api/deps.py` · `api/methods.py` · `openapi.py` · `infra/` · the CI gates ·
`tests/unit/test_error_envelope.py` · `tests/unit/test_governance.py`.

That last pair is the point of the template. They assert that every failure uses the
shared envelope and that auth cannot be quietly disabled outside local development.
Deleting them is how a golden repo stops being golden.

### Fix before production

1. **Replace `BackgroundTasks` with a queue.** The async export loses jobs on a host
   recycle. [ADR 0004](docs/adr/0004-async-exports.md) says exactly what to build;
   roughly a day.
2. **Set `allow_public_database_access = false`** and use a private endpoint.
3. **Add Alembic.** `scripts/schema.sql` bootstraps; it is not a migration tool.
4. **Review the scopes.** Two is right for a sample and probably wrong for you.

---

## Module 1 lab

Participants extend the API with a new resource and watch the governance gates work.
`Product` is implemented here as the worked answer; the `lab/module-1` branch stubs
it with the tests written and failing. See [`docs/07-lab-branches.md`](../../docs/07-lab-branches.md).

1. **Design first.** Write the spec fragment, run `make spectral`, fix the lint errors.
2. **Implement** the router, schema, repository and tests.
3. **Watch CI pass**, then rename a field and watch `oasdiff` fail the build.
4. **Resolve it properly**: additive change, `@deprecated`, a deprecations entry.

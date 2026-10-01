# Repo 1 — `golden-rest-python`

Design-first REST API on Azure. Backs the **Module 1** lab and is the first repo built,
because the cross-cutting concerns (§5–§6 of the shared conventions) get invented here and
then lifted into the platform package.

**Estimated effort: 34h** (plus the cross-cutting work booked in
[`06-build-sequence.md`](06-build-sequence.md)).

---

## What it demonstrates

Resource modelling, OpenAPI as a reviewed artifact, standardised errors and pagination,
versioning and deprecation that is enforced rather than documented, OAuth2 scope checks,
correlation IDs, and a CI pipeline that fails on a breaking contract change.

## Stack

FastAPI + Pydantic v2 · Postgres (asyncpg + SQLAlchemy 2.0) · Azure Container Apps ·
Entra ID · OpenTelemetry → Application Insights.

---

## Tree

```
golden-rest-python/
├── contracts/
│   ├── openapi.yaml                 # generated from code, committed, diffed in CI
│   └── examples/                    # request/response examples referenced from the spec
├── src/orders_api/
│   ├── main.py                      # app factory; ~40 lines, no logic
│   ├── config.py                    # pydantic-settings; fails loudly on missing config
│   ├── api/
│   │   ├── v1/
│   │   │   ├── customers.py
│   │   │   ├── orders.py            # the richest router: filtering, sorting, pagination
│   │   │   └── webhooks.py          # outbound webhook registration + delivery
│   │   └── deps.py                  # auth, db session, pagination params
│   ├── domain/                      # entities + rules, no framework imports
│   ├── repositories/                # persistence; the only place SQL lives
│   ├── schemas/                     # Pydantic request/response models, versioned
│   ├── errors.py                    # Problem Details mapping, shared error codes
│   ├── observability.py             # tracing, structlog, correlation middleware
│   └── security.py                  # JWT validation, scope enforcement
├── tests/
│   ├── unit/
│   ├── integration/                 # testcontainers Postgres, real HTTP via httpx
│   └── contract/                    # schemathesis against the committed spec
├── infra/                           # Terraform: ACA, Postgres, Key Vault, APIM/App Insights
├── load/                            # k6 script proving the p95 SLO
└── .github/workflows/ci.yaml
```

---

## The parts worth building carefully

### Pagination, filtering, sorting — one canonical implementation

Cursor-based by default (`?limit=50&cursor=...`), opaque base64 cursor, `nextCursor` in the
envelope. Offset pagination offered as a documented second option with its trade-off stated.
Filtering uses a small, explicitly-allowlisted grammar (`?status=OPEN&createdAfter=...`) —
**not** a generic query language, and the lab should discuss why.

This is the component most likely to be copy-pasted into real projects, so it deserves to be
genuinely good, fully typed, and reusable from `deps.py`.

### Error handling

A single exception handler maps domain exceptions → Problem Details. Validation errors from
Pydantic are reshaped into the same envelope with field-level detail. Nothing returns a bare
FastAPI default error; a test asserts that every 4xx/5xx has `content-type:
application/problem+json` and a `code`.

### Versioning and deprecation, enforced

- `/v1/` routers; a `/v2/` stub exists so the migration story is concrete rather than theoretical.
- `Deprecation` and `Sunset` headers (RFC 8594) emitted by deprecated operations.
- `contracts/deprecations.yaml` lists operation, deprecated-on, sunset-on, replacement.
  CI fails if an operation is marked deprecated in the spec but absent from this file.

That last rule is small to build and is the clearest example in the whole programme of
"governance implemented as a build gate instead of a policy document".

### Async patterns

One endpoint deliberately uses the async-callback pattern: `POST /v1/orders/{id}/exports`
returns `202` with a status URL, and delivers a webhook with HMAC signing and retry on
completion. This exists so Module 1's "synchronous vs asynchronous" discussion has code
attached to it rather than slides.

---

## CI gates (`ci.yaml`)

Ordered so the cheap gates fail first:

1. `ruff check` + `ruff format --check` + `mypy --strict`
2. `gitleaks detect`
3. `pytest tests/unit` with coverage threshold
4. **Spec freshness** — regenerate `openapi.yaml`, `git diff --exit-code`
5. **`spectral lint`** against the shared DBB ruleset
6. **`oasdiff breaking`** against `main`'s spec → fail unless `breaking-change-approved` label
7. `pytest tests/integration` (testcontainers Postgres)
8. `schemathesis run` against the running app using the committed spec
9. Build image, Trivy scan, push to ACR
10. Terraform `fmt` / `validate` / `plan` (apply on `main` only, via OIDC)
11. On `main`: deploy to ACA, smoke test, publish spec to the API catalog / Pages

Gates 4–6 and 8 are what success criterion #2 measures. They must be real, and participants
must see a PR go red because of them — build a deliberately-breaking example PR as a teaching prop.

---

## Infra (Terraform)

Container Apps environment + app, Azure Database for PostgreSQL Flexible Server, Key Vault,
Log Analytics + Application Insights, user-assigned managed identity with role assignments,
and optionally APIM in front. Plus the dashboard and the p95-latency / error-rate alert rules
as code — success criterion #4 asks for a dashboard and an alert, so they ship in the repo.

---

## Module 1 lab, mapped to this repo

Participants extend the API with a new resource (`Product`) and an operation on it:

1. Design first — write the spec fragment, run Spectral, fix the lint errors.
2. Implement router, schema, repository, tests.
3. Watch CI pass; then deliberately rename a field and watch `oasdiff` fail the build.
4. Resolve it properly: additive change + `@deprecated` + a deprecations entry.

Starter branch ships with the domain and repository layer stubbed and the tests written but
failing. See [`07-lab-branches.md`](07-lab-branches.md).

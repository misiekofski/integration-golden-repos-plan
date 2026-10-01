# Shared conventions

Everything in this document is identical in all three repos. Build it **once**, in the
REST repo, then lift it into `integration-platform` (see [`05-shared-platform.md`](05-shared-platform.md))
before starting the GraphQL repo. Building it three times is the most common way this
kind of effort overruns.

---

## 1. Repository skeleton

Every golden repo has this at the top level, in this order:

```
.
├── README.md                 # quickstart that CI actually runs
├── CONTRIBUTING.md           # branch/PR/review rules
├── Makefile                  # dev, test, lint, contract, up, down, deploy
├── pyproject.toml            # uv-managed, ruff + mypy + pytest config
├── uv.lock
├── Dockerfile                # multi-stage, non-root, distroless-ish runtime
├── compose.yaml              # whole stack locally: app + deps + jwt-issuer + otel-collector
├── .env.example              # never .env
├── .github/
│   ├── workflows/ci.yaml     # one-liner calling the reusable workflow
│   ├── CODEOWNERS
│   └── pull_request_template.md
├── contracts/                # the reviewed artifacts — see §3
├── docs/
│   ├── architecture.md       # one C4-ish container diagram, kept short
│   ├── adr/0001-*.md         # architecture decision records
│   ├── runbook.md            # what to do at 3am
│   └── dbb-mapping.md        # how this maps to API Connect / Solace / Boomi
├── infra/                    # Terraform, see §6
├── src/<package>/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── contract/
└── scripts/
    ├── bootstrap.ps1         # Windows-first — the team is on Windows
    └── bootstrap.sh
```

**`scripts/bootstrap.ps1` is not optional.** The audience is on Windows 11. A repo whose
quickstart only works on macOS burns the first 45 minutes of every lab.

---

## 2. Toolchain

| Concern | Choice | Notes |
|---|---|---|
| Python | 3.12 | pinned in `.python-version` |
| Packaging / venv | `uv` | fast enough that `make dev` from cold is <30s |
| Lint + format | `ruff` | one tool, no black/isort/flake8 stack |
| Types | `mypy --strict` | non-negotiable in the golden repo; teams may relax it |
| Tests | `pytest`, `pytest-asyncio`, `testcontainers` | |
| Local stack | Docker Compose | app, Postgres, Azurite, local JWT issuer, OTel Collector |
| IaC | Terraform ≥1.9, `azurerm` provider | remote state in a training storage account |

---

## 3. Contracts are files, not side effects

| Repo | Contract artifact | Lint | Breaking-change gate | Consumer test |
|---|---|---|---|---|
| REST | `contracts/openapi.yaml` | `spectral lint` with a shared ruleset | `oasdiff breaking` vs `main` | `schemathesis run` |
| GraphQL | `contracts/schema.graphql` | `graphql-schema-linter` | `graphql-inspector diff` vs `main` | persisted-query suite |
| ETL | `contracts/*.data-contract.yaml` | custom JSON Schema validation | field-level compat check | `pandera` schema assert |

Rules that apply to all three:

- **The committed contract is the source of truth in review.** A PR that changes behaviour
  but not the contract file is wrong; a PR that changes the contract shows the diff to the
  reviewer. This is the single highest-value habit the training can install.
- CI regenerates the contract from code and **fails if the committed file is stale**. This
  is what stops the artifact rotting.
- Breaking changes fail the build. Overriding requires the `breaking-change-approved`
  label plus a deprecation entry — which teaches the governance behaviour rather than
  just asserting it.

A shared Spectral ruleset (`integration-platform/spectral/dbb.yaml`) encodes the REST style
guide: naming, required `operationId`, pagination parameter shape, mandatory error
responses, 1 MB payload note, required `description` on every schema property.

---

## 4. Error taxonomy

One error model, expressed natively per protocol.

- **REST**: RFC 9457 Problem Details (`application/problem+json`), with `type`, `title`,
  `status`, `detail`, `instance`, plus two extensions: `code` (stable machine-readable
  string) and `correlationId`.
- **GraphQL**: errors carry `extensions.code` from the same enum, `extensions.correlationId`,
  and never leak stack traces or internal messages in production.
- **ETL**: failures are classified into the same enum and written to the run record and the
  dead-letter payload envelope.

The enum itself lives in the shared platform package — roughly 15 codes
(`VALIDATION_FAILED`, `NOT_FOUND`, `CONFLICT`, `UPSTREAM_TIMEOUT`, `RATE_LIMITED`,
`CONTRACT_VIOLATION`, `SCHEMA_DRIFT`, …). Keep it small; a 60-code taxonomy is never used.

---

## 5. Observability

**Correlation ID propagation is the thing that makes Day 3 land.** Build it properly.

- W3C Trace Context (`traceparent`) is the transport. `X-Correlation-Id` is accepted and
  generated at the edge for humans and for systems that don't speak W3C.
- ASGI middleware puts the ID in a `contextvar`; the logging filter stamps every record.
- Logs are **structured JSON** — `structlog` — with a fixed base set of fields:
  `timestamp`, `level`, `message`, `service`, `env`, `correlation_id`, `trace_id`,
  `span_id`, `code` (on errors).
- OpenTelemetry SDK with auto-instrumentation for FastAPI/httpx/psycopg, exported OTLP to
  a local Collector in dev and to Application Insights (and/or New Relic) in Azure.
- **The ETL hop is the interesting part**: when the pipeline reads a blob or a queue
  message, it extracts `traceparent` from blob metadata / message properties and continues
  the trace. Lab participants should be able to click one trace from an HTTP POST through
  to the pipeline run that processed the record. Build this early; it is the demo that
  sells the whole programme.
- Metrics: RED for services (rate, errors, duration), plus per-pipeline
  `records_in`, `records_out`, `records_quarantined`, `run_duration`.
- One Terraform-managed dashboard and one alert rule per repo, checked in as code.

---

## 6. Security defaults

- **No secrets in the repo, ever.** `gitleaks` runs in CI and in a pre-commit hook.
  `.env` is gitignored; `.env.example` holds names only.
- `DefaultAzureCredential` everywhere: managed identity in Azure, developer credentials
  locally. No connection strings with keys, no SAS tokens in config.
- Key Vault references for anything genuinely secret, resolved at startup, never logged.
- Terraform assigns least-privilege RBAC roles; no `Contributor` on a resource group.
- GitHub → Azure via **OIDC federated credentials**. No service principal secrets in
  repository secrets. Demonstrating this is itself a strong training moment.
- Token validation: JWKS cached, `iss`/`aud`/`exp` verified, scope checked per operation,
  clock skew handled. A deliberately-broken variant lives in the lab as a "find the bug".
- Local dev uses a containerised self-signed JWT issuer so no tenant access is needed to
  start. This also makes auth testable in CI.

---

## 7. Branching, versioning, release

- Trunk-based: short-lived branches into `main`, squash merge, linear history.
- Conventional Commits → `release-please` for changelog and tags.
- API versioning: URL major version (`/v1/`) for REST; GraphQL evolves additively with
  `@deprecated` and a published removal date. The deprecation policy is a document in the
  repo with dates, not a principle.
- Container images tagged with semver + git SHA; deploys are by digest.

---

## 8. What the README must contain

A template README is a product. Required sections:

1. **What this service is** — two sentences, and what it is *not*.
2. **Quickstart** — `git clone`, `make dev`, a working curl/query, under 5 minutes.
3. **Architecture** — one diagram, five bullets.
4. **The contract** — where it lives, how to change it, what will fail in CI.
5. **Running tests** — unit / integration / contract, and what each is for.
6. **Deploying** — what Terraform creates, what CI does, how to roll back.
7. **Observability** — where the logs, traces, dashboard and alerts are.
8. **Ownership** — team, on-call, SLA, link to the runbook.
9. **How to use this as a template** — the find-and-replace list, what to delete.

CI runs sections 2 and 5 on a clean runner weekly. A README that has silently stopped
working is worse than no README.

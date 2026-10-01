# Build sequence

Nine phases. The ordering is chosen so the riskiest and most-shared work happens first, and
so there is a demonstrable thing at the end of every phase.

**Total: ~195h of repo work**, which sits inside the ~317h full programme estimate — the
remainder is slides, labs, environment, dry run and documentation
(see [`08-definition-of-done.md`](08-definition-of-done.md) for how the two reconcile).

---

## Phase 0 — Unblock the environment (2h of work, weeks of lead time)

**Do this on day one, before any code.** It is the critical path and nothing else on it is
within your control.

- Request the training Azure subscription, with a budget cap and an owner.
- Request Entra ID permissions to create app registrations (per participant, so delegated
  or a pre-created pool).
- Request the GitHub org / repo creation rights and an Azure Artifacts or GitHub Packages feed.
- Confirm [D7](00-decisions.md#d7-which-dbb-mandated-products-appear-in-the-labs) —
  if the labs must use real API Connect / Solace / Boomi, procurement starts now too.

Everything downstream can proceed locally without these. Only *deployment* is blocked — which
is why the local-first rule in the conventions matters.

---

## Phase 1 — Decisions and skeleton (14h)

- Work [`00-decisions.md`](00-decisions.md) to a signed decision log. ~4h including the meeting.
- Sample domain model, seed data generator, shared fixtures. ~4h.
- Repo skeleton, `Makefile`, `compose.yaml`, bootstrap scripts for Windows and Unix. ~4h.
- The local JWT issuer container. ~2h. *Build this now* — it unblocks all auth work
  without a tenant.

**Exit:** `make dev` starts an empty stack on a clean Windows machine in under 5 minutes.

---

## Phase 2 — REST repo, core (22h)

Domain, repositories, routers, pagination/filtering/sorting, Problem Details, Pydantic
schemas, the async-callback + webhook endpoint, unit and integration tests with
testcontainers.

**Exit:** the API works locally, `pytest` is green, `openapi.yaml` is generated and committed.

---

## Phase 3 — Cross-cutting concerns, inline (24h)

Written inside the REST repo, deliberately:

- structlog + JSON logging with base fields (4h)
- OpenTelemetry setup, exporters, FastAPI/httpx/psycopg instrumentation (6h)
- correlation ID contextvar, middleware, W3C propagation, **and the blob/queue carriers**
  the ETL repo will need (6h)
- JWT validation, JWKS cache, scope enforcement, `DefaultAzureCredential`, Key Vault config (8h)

**Exit:** one HTTP request produces a trace, a correlated structured log line, and a
Problem Details error with a stable code. Demo it to yourself; this is the spine of the
whole programme.

---

## Phase 4 — Extract `integration-platform` (12h)

Move Phase 3 into the shared package, publish v0.1.0 to the feed, make the REST repo consume
it, confirm nothing broke. Write the three reusable CI workflows and the four Terraform
modules here.

**Exit:** REST repo depends on a published package version; `ci.yaml` in the REST repo is
~10 lines.

**Do not skip or defer this phase.** Deferring it is the single largest rework risk in the plan.

---

## Phase 5 — REST repo, CI gates and infra (18h)

Spectral ruleset, spec-freshness gate, `oasdiff` breaking-change gate, Schemathesis contract
tests, deprecations file + its enforcement, gitleaks, Trivy. Terraform for ACA, Postgres,
Key Vault, App Insights, dashboard, alert rules. GitHub→Azure OIDC federation. k6 load script
proving the p95 SLO.

**Exit:** a PR that renames a response field goes red with a readable `oasdiff` message, and
`main` deploys to Azure automatically. **Repo 1 done.**

---

## Phase 6 — GraphQL repo (30h)

Schema and types (6h) · resolvers and DataLoaders (6h) · the query-count test harness (4h) ·
cost/depth extensions and persisted queries (5h) · field-level authorisation (3h) · GraphQL
tracing, operation-name metrics, dashboard (3h) · CI gates incl. `graphql-inspector` (3h).

Infra is largely a reuse of the Terraform modules, which is the first payoff from Phase 4.

**Exit:** the N+1 test fails without the loader and passes with it; a breaking schema change
fails CI. **Repo 2 done.**

---

## Phase 7 — ETL repo (35h)

Dagster project, assets, IO managers (8h) · sources: REST incremental, blob, stream (6h) ·
data contracts + Pandera generation (8h) · quality checks, quarantine, replay (6h) · schema
evolution detection (4h) · trace continuation end-to-end (3h, mostly wiring since the
carriers exist from Phase 3).

**Exit:** bad data quarantines and blocks downstream; a replay clears it; one trace spans
REST → pipeline → store. **Repo 3 done.**

---

## Phase 8 — Templating, catalog, docs (20h)

- Convert all three to GitHub template repositories; find-and-replace list; a
  `scripts/rename.ps1` that renames the package and project in one command (4h).
- Create a throwaway repo from each template and run it end to end — the templates must be
  verified, not assumed (3h).
- The catalog YAML + static renderer + Pages publish (6h).
- READMEs, architecture diagrams, ADRs, runbooks, `dbb-mapping.md` per repo (7h).

**Exit:** `Use this template` → working, compliant, deployed service in under an hour.

---

## Phase 9 — Lab branches and rehearsal (18h, plus the programme-level dry run)

Per [`07-lab-branches.md`](07-lab-branches.md): starter branches, failing tests, lab guides,
checkpoint tags, and the deliberately-broken teaching props.

---

## Critical path and parallelism

```
Phase 0 (lead time) ─────────────────────────────────────────┐
                                                             ▼
Phase 1 ─► Phase 2 ─► Phase 3 ─► Phase 4 ─┬─► Phase 5 ──┐
                                           └─► Phase 6 ──┼─► Phase 8 ─► Phase 9
                                               Phase 7 ──┘
```

- Phases 5, 6 and 7 can run in parallel **only after Phase 4**. With one person they are
  sequential, which is the realistic assumption.
- Phase 7 depends on Phase 2 being deployed somewhere the pipeline can pull from — or on a
  recorded fixture. Build the fixture path first so Phase 7 is not blocked by Azure access.
- With a second engineer, the realistic saving is ~5 weeks → ~3.5 weeks, not half, because
  Phases 1–4 barely parallelise.

## Calendar

| Availability | Repo work (195h) | Full programme (317h) |
|---|---|---|
| 100% (6h/day) | ~6.5 weeks | ~10.5 weeks |
| 60% | ~11 weeks | ~18 weeks |
| 60%, two people | ~7 weeks | ~11 weeks |

If the training date is fixed and closer than this, cut scope using the list in
[`08-definition-of-done.md`](08-definition-of-done.md#if-the-date-moves-in) — do not cut
Phase 3, Phase 4 or Phase 9.

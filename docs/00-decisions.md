# Decisions to lock before writing code

Each of these changes the shape of all three repos. Deciding them late is the single
biggest source of rework in this plan. Recommendation given for each; the point is to
get a yes/no, not to debate.

---

## D1. CI/CD platform: GitHub Actions or Azure DevOps?

Go with github actions for now.

---

## D2. Compute target: Azure Container Apps or Azure Functions?

**Recommendation: Azure Container Apps** for both REST and GraphQL.

- One container image works locally, in CI, and in Azure — participants debug the same
  artifact they deploy.
- GraphQL in particular wants a long-lived process (DataLoader batching, schema warm-up,
  persisted-query cache); the Functions model fights that.
- Scale-to-zero keeps the training environment cheap.

Functions remain a legitimate choice for event-triggered glue, and the ETL repo uses them
for blob-triggered ingest. Document that as the split rather than picking one for everything.

A: Azure functions.
---

## D3. Orchestrator for ETL: Dagster, Azure Data Factory, or Managed Airflow?

**Recommendation: Dagster.**

- Software-defined assets give lineage and run history **for free**, which is success
  criterion #5 and target-state "basic lineage and run history visible".
- It is Python. The audience is high-proficiency Python. ADF's visual authoring teaches
  them nothing transferable and makes the lab a click-through.
- Runs locally via `dagster dev` — no Azure needed to do the lab.
- Deploys to Container Apps, so it reuses D2's infrastructure.

A:  Yes, Dagster.

---

## D4. GraphQL library: Strawberry or Ariadne?

The brief says *schema-first*. The naive reading points at Ariadne.

**Recommendation: Strawberry, with the SDL exported and checked in.**

- Strawberry is typed Python, `mypy --strict` clean, and matches the team's strengths.
- `strawberry export-schema` writes `schema.graphql`; CI fails if the committed file is
  stale, and `graphql-inspector diff` gates breaking changes against `main`.
- That gives you the governance property schema-first is actually *for* (the schema is a
  reviewed artifact in the PR) without hand-writing resolver glue.

Say this explicitly in the training — "schema-first is a workflow, not a library choice" —
because it is a genuinely useful idea for the team.

A: Go with Strawberry.

---

## D5. Do we build the shared `integration-platform` repo?

**Recommendation: yes.** See [`05-shared-platform.md`](05-shared-platform.md) for scope and
the fallback. Cost ~25–30h; it is what keeps the three templates consistent after month three.

A: Yes. Everything in current repo (monorepo)

---

## D6. Lab environment: shared resource group or one per participant?

**Recommendation: one resource group per participant**, inside a single training
subscription, provisioned by a Terraform loop over a list of participants, with a budget
alert and an auto-teardown on day +7.

- Isolation means one participant's broken deploy does not block the room.
- It makes the Terraform lab real rather than a simulation.
- Cost is roughly €15–30 per participant for the week if everything scales to zero.

Shared RG saves ~10h of setup and costs you a day of delivery friction. Not worth it with
80% hands-on.

A: One resource per participant.

---

## D7. Which DBB-mandated products appear in the labs?

IBM API Connect, Solace Event Mesh, Boomi, New Relic.

**Recommendation: demo, don't lab.**

- Labs run against open, locally-runnable equivalents (the FastAPI service directly, a
  local broker for events, OpenTelemetry Collector → Application Insights).
- Each module gets a 20-minute "and here is how this maps to the DBB platform" segment
  with a recorded walkthrough of the real product.
- The Golden Repo carries a `docs/dbb-mapping.md` showing the deltas: gateway policy
  snippets for API Connect, topic naming for Solace/EDM, payload and latency budgets.

A: Demo, not labs

---

## D8. Auth model for the labs

**Recommendation: Entra ID (Azure AD) with two app registrations per participant** —
one API app exposing scopes, one client app — plus managed identity for
service-to-service and Key Vault access.

- Client credentials flow for machine-to-machine, auth code + PKCE demoed for delegated.
- mTLS is demonstrated at the Container Apps ingress level in a walkthrough, not built by
  participants; it is a 10-minute concept and a 3-hour yak-shave.
- Local dev uses a tiny self-signed JWT issuer in Docker so nobody is blocked by tenant
  access on day one. This is important — build it early.

Yup. Youre right
---

## Decision log

| # | Decision | Recommended | Chosen | Decided by | Date |
|---|---|---|---|---|---|
| D1 | CI platform | GitHub Actions | **GitHub Actions** | M. Dobrzycki | 2026-10-01 |
| D2 | Compute | Container Apps | **Azure Functions** ⚠️ | M. Dobrzycki | 2026-10-01 |
| D3 | Orchestrator | Dagster | **Dagster** | M. Dobrzycki | 2026-10-01 |
| D4 | GraphQL library | Strawberry + exported SDL | **Strawberry** | M. Dobrzycki | 2026-10-01 |
| D5 | Shared platform repo | Yes (separate repo) | **Yes, as a monorepo** ⚠️ | M. Dobrzycki | 2026-10-01 |
| D6 | Lab environment | RG per participant | **RG per participant** | M. Dobrzycki | 2026-10-01 |
| D7 | DBB products | Demo, not lab | **Demo, not lab** | M. Dobrzycki | 2026-10-01 |
| D8 | Auth | Entra ID + local JWT issuer | **Entra ID + local JWT issuer** | M. Dobrzycki | 2026-10-01 |

⚠️ marks the two choices that differ from the recommendation and therefore change work
described elsewhere in the plan.

## What the two deviations change

**D2 — Azure Functions instead of Container Apps.** The REST and GraphQL services are
hosted by the Functions runtime rather than a container platform.

- The application is unaffected: `create_app()` returns a plain ASGI app, and
  `function_app.py` wraps it in `AsgiFunctionApp`. uvicorn, the Functions host and the
  tests all serve the same object.
- The 230-second platform request ceiling is now a design constraint, not a footnote.
  It is the reason the order export is asynchronous rather than merely slow.
- Cold starts are real on a consumption plan. Production uses Elastic Premium with an
  always-ready instance; the training environment does not, so participants see one.
- Terraform creates a Function App and plan rather than a Container Apps environment.
- **This decision is most costly for repo 2.** GraphQL wants a long-lived process for
  DataLoader batching and a warm persisted-query cache. The argument is recorded in
  [`repos/golden-rest-python/docs/adr/0001-compute-target.md`](../repos/golden-rest-python/docs/adr/0001-compute-target.md)
  so repo 2's authors inherit it rather than rediscovering it; splitting the decision
  per repo is cheaper than migrating later.

**D5 — one monorepo instead of four repositories.** `integration-platform` is a
workspace package here, not a separate published repository.

- Layout: `packages/integration-platform/` (the shared library), `repos/<name>/` (the
  three golden repos), `spectral/` (the shared ruleset), `tools/` (the local JWT
  issuer), `.github/workflows/` (one reusable workflow, one thin caller per repo).
- A change to the shared platform and its three consumers is **one atomic PR**, which
  removes the version-skew problem the separate repo would have created. That is a real
  gain, not a consolation.
- The cost is that the three repos are no longer independently `Use this template`-able
  from GitHub. A `scripts/extract_template.py` that materialises `repos/<name>/` plus
  the vendored platform package into a standalone repo is the answer, and it is not
  built yet — the first team that needs it should build it.
- CI needs path filters, which `ci-rest.yaml` has: a GraphQL change must not re-run the
  REST suite, but a change to `packages/integration-platform/` or `spectral/` must
  re-run everything, because it can break anything.

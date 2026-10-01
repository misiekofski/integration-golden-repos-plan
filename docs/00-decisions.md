# Decisions to lock before writing code

Each of these changes the shape of all three repos. Deciding them late is the single
biggest source of rework in this plan. Recommendation given for each; the point is to
get a yes/no, not to debate.

---

## D1. CI/CD platform: GitHub Actions or Azure DevOps?

**Why it matters:** every quality gate, every reusable workflow, and roughly 20h of
pipeline work is written twice if this is ambiguous.

**Recommendation: GitHub Actions**, if the repos live on GitHub. Reusable workflows
(`workflow_call`) give the template repos a one-line CI file, which is what makes the
gates survive contact with a team that wants to move fast.

**If DBB mandates Azure DevOps**, that is fine but decide now: the equivalent is a
pipeline template repo with `extends:`. Budget +12h, and note the OIDC federation to
Azure works in both.

**Do not do both.** Supporting two CI systems in a template repo is how templates die.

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

---

## D3. Orchestrator for ETL: Dagster, Azure Data Factory, or Managed Airflow?

**Recommendation: Dagster.**

- Software-defined assets give lineage and run history **for free**, which is success
  criterion #5 and target-state "basic lineage and run history visible".
- It is Python. The audience is high-proficiency Python. ADF's visual authoring teaches
  them nothing transferable and makes the lab a click-through.
- Runs locally via `dagster dev` — no Azure needed to do the lab.
- Deploys to Container Apps, so it reuses D2's infrastructure.

**ADF is the right answer if** DBB mandates it or if the real pipelines are already there.
In that case keep Dagster-style asset thinking in the docs and lab on ADF; budget +15h and
accept a weaker local-dev story.

**Airflow** only if the org already runs it. Azure Managed Airflow adds cost and an
environment that takes ~30 min to spin up — bad for a lab.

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

**Pick Ariadne instead if** the org already has a schema registry that generates SDL, or if
non-engineers are expected to edit the schema.

---

## D5. Do we build the shared `integration-platform` repo?

**Recommendation: yes.** See [`05-shared-platform.md`](05-shared-platform.md) for scope and
the fallback. Cost ~25–30h; it is what keeps the three templates consistent after month three.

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

**Lead-time risk:** subscription + Entra app registrations + RBAC can take weeks. Raise
this request on day one of prep, before any repo work. It is the critical path.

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

**If the labs must run on the real products:** add 40–80h and a procurement dependency for
per-participant sandboxes. Decide before build starts, not during.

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

---

## Decision log

| # | Decision | Recommended | Chosen | Decided by | Date |
|---|---|---|---|---|---|
| D1 | CI platform | GitHub Actions | | | |
| D2 | Compute | Container Apps | | | |
| D3 | Orchestrator | Dagster | | | |
| D4 | GraphQL library | Strawberry + exported SDL | | | |
| D5 | Shared platform repo | Yes | | | |
| D6 | Lab environment | RG per participant | | | |
| D7 | DBB products | Demo, not lab | | | |
| D8 | Auth | Entra ID + local JWT issuer | | | |

The rest of this plan assumes the recommended column. Where a different choice changes the
work materially, the affected document says so.

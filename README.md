# Integration Golden Repos — Build Plan

Plan for building the three reference ("golden") repositories that back the 3-day
**Software Integration (REST APIs, GraphQL, ETL)** training, and that the team keeps
using afterwards as the starting point for every new integration.

| Repo | Purpose | Backs |
|---|---|---|
| `golden-rest-python` | Design-first REST API on Azure | Module 1 lab |
| `golden-graphql-python` | Secure, observable GraphQL service | Module 2 lab |
| `golden-etl-python` | Orchestrated ETL/ELT with data quality | Module 3 lab |

Each one is a **GitHub template repository**: `Use this template` → a new integration
project that is already compliant on day zero (contracts, security, observability,
CI gates, IaC). The training is the mechanism that gets the team to adopt them; the
repos are the asset that outlives the training.

## The one non-obvious design decision

These three repos share a large amount of code: auth, correlation IDs, OpenTelemetry
wiring, error taxonomy, config loading, Terraform modules, CI workflows. Copying that
into three places means it drifts within a quarter and the "standard" stops being one.

**Recommendation: a fourth repo, `integration-platform`**, holding a published Python
package plus reusable CI workflows and Terraform modules that all three templates depend
on. Cost: ~25–30h extra up front. Payoff: a security or observability fix ships once,
and the Golden Repo stays golden. See [`docs/05-shared-platform.md`](docs/05-shared-platform.md).

If that is rejected, the fallback is vendored copies under `src/<pkg>/platform/` with a
drift-check CI job — covered in the same document.

## Read in this order

1. [`docs/00-decisions.md`](docs/00-decisions.md) — **start here.** Eight choices to lock before any code is written.
2. [`docs/01-shared-conventions.md`](docs/01-shared-conventions.md) — what is identical across all three repos.
3. [`docs/02-repo-rest.md`](docs/02-repo-rest.md) — REST repo: tree, components, CI gates.
4. [`docs/03-repo-graphql.md`](docs/03-repo-graphql.md) — GraphQL repo.
5. [`docs/04-repo-etl.md`](docs/04-repo-etl.md) — ETL/ELT repo.
6. [`docs/05-shared-platform.md`](docs/05-shared-platform.md) — the shared library / IaC / CI modules.
7. [`docs/06-build-sequence.md`](docs/06-build-sequence.md) — build order, phases, hours, critical path.
8. [`docs/07-lab-branches.md`](docs/07-lab-branches.md) — how the repos become labs without forking the content.
9. [`docs/08-definition-of-done.md`](docs/08-definition-of-done.md) — per-repo acceptance checklist, traced to the training success criteria.

## The sample domain

All three repos model **the same domain** — `Customer`, `Order`, `OrderLine`, `Product`.
This is deliberate and matters more than it looks:

- Participants learn one domain, then see it expressed three ways (resource, graph, pipeline).
- Module 3's ETL pipeline can legitimately ingest Module 1's REST API and feed Module 2's
  GraphQL read model, so Day 3 ties the three days together instead of being a third topic.
- One set of seed data, one set of fixtures, one Terraform data layer.

Do not let the three repos drift into three different sample domains. It costs ~20h extra
and makes the final day worse.

## Shared ground rules for all three repos

- **Python 3.12**, `uv` for dependency management, `ruff` + `mypy --strict` in CI.
- **The contract is a file in the repo**, not a side effect of the code. `openapi.yaml`,
  `schema.graphql`, `contracts/*.yaml` are checked in and diffed on every PR.
- **No secrets, ever.** Managed identity + Key Vault only; a repo scanner fails the build.
- **Everything emits a correlation ID**, and the ID survives REST → GraphQL → ETL hops.
- **`make dev` runs the whole thing locally** with no Azure subscription. Azure is for
  deployment, never a prerequisite for a participant to start coding.
- **README is a tested artifact**: a CI job runs the quickstart on a clean runner.

## Status

Planning. Nothing built yet. First action is [`docs/00-decisions.md`](docs/00-decisions.md).

# Integration Golden Repos

This repository holds **two trainings**:

| Training | Start here |
|---|---|
| **Heineken Task Management: DevOps Evolution** (3 days, Azure Functions + Azure Pipelines) | [`v3-training.md`](v3-training.md) → [`training/`](training/README.md) for labs and slides · [`v3-architecture-options.md`](v3-architecture-options.md) for the architecture deep dive · [`client/`](client/) for meeting notes and diagrams |
| **Software Integration golden repos** (REST, GraphQL, ETL) | The rest of this README |

---

The three reference ("golden") repositories that back the 3-day **Software
Integration (REST APIs, GraphQL, ETL)** training, and that the team keeps using
afterwards as the starting point for every new integration.

| Repo | Purpose | Backs | Status |
|---|---|---|---|
| [`repos/golden-rest-python`](repos/golden-rest-python/) | Design-first REST API on Azure Functions | Module 1 lab | **Built** |
| `repos/golden-graphql-python` | Secure, observable GraphQL service | Module 2 lab | Planned — [doc 03](docs/03-repo-graphql.md) |
| `repos/golden-etl-python` | Orchestrated ETL/ELT with data quality | Module 3 lab | Planned — [doc 04](docs/04-repo-etl.md) |

Using one as a template produces a project that is already compliant on day zero:
contracts, security, observability, CI gates and IaC are wired. The training is the
mechanism that gets the team to adopt them; the repos are the asset that outlives it.

## Layout

The eight decisions are locked ([`docs/00-decisions.md`](docs/00-decisions.md)). Two
differ from the plan's recommendation and shape everything below: **D2 — Azure
Functions**, not Container Apps; **D5 — one monorepo**, not four repositories.

```
.
├── packages/integration-platform/   # the shared library: errors, observability,
│                                    # security, config, pagination (doc 01 §4-§6)
├── repos/golden-rest-python/        # Module 1's reference REST service (doc 02)
├── spectral/dbb.yaml                # the REST style guide, executable
├── tools/jwt-issuer/                # local OIDC issuer, so day one is not blocked
├── .github/workflows/               # one reusable workflow, one caller per repo
├── Makefile / make.ps1              # same targets; the team is on Windows
└── docs/                            # the plan this implements
```

A change to the shared platform and all three consumers is **one atomic PR**, which
is the real win of the monorepo over the separate `integration-platform` repository
the plan recommended. The cost — the repos are no longer independently
`Use this template`-able — and the fix for it are recorded in
[`docs/00-decisions.md`](docs/00-decisions.md#what-the-two-deviations-change).

## Start here

```bash
make install     # Windows: .\make.ps1 install
make check       # lint, mypy --strict, tests, contract freshness
```

Then [`repos/golden-rest-python/README.md`](repos/golden-rest-python/README.md) — its
quickstart gets a working API in under five minutes, and CI runs that quickstart
weekly on clean Ubuntu **and Windows** runners.

## What is enforced, not merely documented

The gates are the point. Each one is a habit that would otherwise need a reviewer to
say the same thing every week:

| Gate | Fails when |
|---|---|
| spec freshness | The committed contract and the code disagree |
| spectral | The contract breaks the [shared style guide](spectral/dbb.yaml) |
| oasdiff | A change breaks consumers without the `breaking-change-approved` label |
| deprecations | An operation is deprecated with no dated register entry, **or has passed its sunset date and is still served** |
| schemathesis | The service does something its contract does not describe |
| gitleaks | A secret reaches a commit |
| task parity | `Makefile` and `make.ps1` have drifted |

The sunset rule is the one worth copying into anything: on the date you promised, the
build goes red until the operation is gone. See
[ADR 0005](repos/golden-rest-python/docs/adr/0005-deprecation-as-a-build-gate.md).

## The plan

Docs 01 and 02 are **implemented**; the rest are still the plan.

1. [`docs/00-decisions.md`](docs/00-decisions.md) — the eight choices, now decided. **Start here.**
2. [`docs/01-shared-conventions.md`](docs/01-shared-conventions.md) — what is identical across all three repos. ✅ built as `packages/integration-platform/` + the shared tooling.
3. [`docs/02-repo-rest.md`](docs/02-repo-rest.md) — REST repo: tree, components, CI gates. ✅ built as `repos/golden-rest-python/`.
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

**Docs 01 and 02 are implemented.** The shared platform package and the REST golden
repo are built, tested and gated: 236 tests pass, `ruff` and `mypy --strict` are
clean, the contract regenerates reproducibly, and the deprecation register agrees
with it.

Verified locally: lint, types, unit tests, contract tests (schemathesis), contract
freshness, the deprecation gate, task-runner parity, and an end-to-end auth round
trip through the local JWT issuer.

**Not verified locally**, because the tooling is not installed on this machine — all
of it runs in CI: the integration suite (needs Docker; it skips cleanly without it),
`spectral` and `oasdiff` (need Node and Docker), the image build and Trivy scan, and
`terraform fmt / validate / plan`.

Next: [`docs/03-repo-graphql.md`](docs/03-repo-graphql.md), which lifts the platform
package rather than re-inventing it — the sequencing doc 01 insists on, and the main
reason doc 02 was built first.

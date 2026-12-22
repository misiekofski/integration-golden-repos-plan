# Integration training: plans, labs and golden repos

This repository contains two things:

1. **The Heineken Task Management DevOps Evolution training**: a 3-day training for the
   Task Management team (Connected Production / Connected Quality) on Azure Functions,
   Azure Pipelines, observability and reliable integrations. Plans, labs, slides and client
   source material. **This is what the group uses now.**
2. **The golden reference repos**: production-grade reference code (a REST service on
   Azure Functions and a shared integration-platform library) with enforced CI gates. They
   were built for a separate Software Integration training (REST, GraphQL, ETL), and the
   Heineken training reuses them as reference code on Days 2 and 3.

---

## Part 1: Heineken DevOps Evolution training

### Read in this order

| # | Document | What it is |
|---|---|---|
| 1 | [`v3-training.md`](v3-training.md) | The 3-day plan: current state from the kick-off meeting, the Conway's Law diagnosis, target state, agenda per day, 90-day roadmap, open questions |
| 2 | [`v3-architecture-options.md`](v3-architecture-options.md) | Deep dive: Functions vs alternatives, "what code is deployed where", their ops webapp, New Relic as the log store, retries/DLQ/replay |
| 3 | [`training/day1/README.md`](training/day1/README.md) | Day 1 run sheet: schedule, setup, tools, trainer checklist |
| 4 | Day 1 lab guides | [`lab0-vsm.md`](training/day1/lab0-vsm.md) · [`lab1-branching.md`](training/day1/lab1-branching.md) · [`lab2-artifact.md`](training/day1/lab2-artifact.md) · [`adr-001` template](training/day1/adr-001-branching-and-promotion.md) |
| 5 | Day 2 run sheet | [`training/day2/README.md`](training/day2/README.md): Labs 3–5, pipeline YAML, Terraform, local pipeline |
| 6 | Day 3 run sheet | [`training/day3/README.md`](training/day3/README.md): Labs 6–8, ADR-004, 90-day roadmap |
| 7 | Slides | One deck per day: [`day1`](training/day1/slides/), [`day2`](training/day2/slides/), [`day3`](training/day3/slides/); rendered by GitHub Pages (see below) |

### Status

| Day | Theme | Material |
|---|---|---|
| 1 | See the system: flow, Conway, the branch model | **Ready**: labs, tools, tests, slides |
| 2 | Ship safely: pipeline, quality gates, releases, subscription | **Labs ready** ([`training/day2/`](training/day2/README.md)): pipeline YAML + local pipeline, flags, RFC + Terraform, slides |
| 3 | Run and evolve: observability, reliability, platform choice | **Labs ready** ([`training/day3/`](training/day3/README.md)): OTel tracer, SLO, reliable-intake simulator, ADR-004, roadmap, slides |

### Try the Day 1 labs

Needs Git ≥ 2.40 and Python 3.12 (or `uv`). No Azure access, no client code. Lab 6 also needs the OpenTelemetry SDK (`uv run` has it).

```powershell
python training/day1/tools/sandbox.py create --model current ..\tm-lab\current
python training/day1/tools/envmap.py ..\tm-lab\current
```

Check the lab tools before a delivery:

```bash
uv run pytest training -q
```

### Slides on GitHub Pages

[`.github/workflows/slides-pages.yaml`](.github/workflows/slides-pages.yaml) renders every
`training/*/slides/` deck with [`training/tools/build_slides.py`](training/tools/build_slides.py)
and publishes it when the slides change on `main`. It runs only after Pages is enabled
(Settings → Pages → Source: GitHub Actions).

> A Pages site is public on the internet even though this repository is private (unless the
> account is on GitHub Enterprise Cloud with Pages access control). The slides name the client
> and describe its systems. Decide that before enabling Pages.

Local preview: `python training/tools/build_slides.py --index site training/day1/slides`,
then open `site/day1/index.html`.

### Layout

```
.
├── v3-training.md                 # the 3-day plan
├── v3-architecture-options.md     # architecture & operations deep dive
├── client/                        # kick-off meeting notes (PDF), architecture diagram
└── training/
    ├── day1/                      # labs, tools (stdlib Python), tests, slides
    ├── day2/                      # labs, pipeline YAML, Terraform, local pipeline, tests
    ├── day3/                      # tracing lab, flow simulator, SLO, ADR-004, roadmap
    ├── reference/                 # raw material from earlier drafts, input for Days 2–3
    └── tools/build_slides.py      # renders slide decks for GitHub Pages
```

---

## Part 2: Golden reference repos

Reference repositories that make a new integration compliant on day zero: contracts,
security, observability, CI gates and IaC are already wired. The Heineken training uses
them as worked examples: the framework-agnostic core on Azure Functions
([ADR 0001](repos/golden-rest-python/docs/adr/0001-compute-target.md)), the shared
observability and error handling in `packages/integration-platform`, and contract tests.

| Repo | Purpose | Status |
|---|---|---|
| [`repos/golden-rest-python`](repos/golden-rest-python/) | Design-first REST API on Azure Functions | **Built** |
| `repos/golden-graphql-python` | Secure, observable GraphQL service | Planned: [doc 03](docs/03-repo-graphql.md) (not in Heineken scope) |
| `repos/golden-etl-python` | Orchestrated ETL/ELT with data quality | Planned: [doc 04](docs/04-repo-etl.md) |

### Layout

The eight design decisions are recorded in [`docs/00-decisions.md`](docs/00-decisions.md).
Two differ from the original recommendation: **D2: Azure Functions**, not Container Apps;
**D5: one monorepo**, not four repositories.

```
.
├── packages/integration-platform/   # shared library: errors, observability,
│                                    # security, config, pagination
├── repos/golden-rest-python/        # reference REST service
├── spectral/dbb.yaml                # the REST style guide, executable
├── tools/jwt-issuer/                # local OIDC issuer for offline development
├── .github/workflows/               # one reusable workflow, one caller per repo
├── Makefile / make.ps1              # same targets on Linux/macOS and Windows
└── docs/                            # the plan the golden repos implement
```

### Start here

```bash
make install     # Windows: .\make.ps1 install
make check       # lint, mypy --strict, tests, contract freshness
```

Then [`repos/golden-rest-python/README.md`](repos/golden-rest-python/README.md). Its
quickstart gets a working API in under five minutes, and CI runs it weekly on clean Ubuntu
and Windows runners.

### What is enforced, not merely documented

| Gate | Fails when |
|---|---|
| spec freshness | The committed contract and the code disagree |
| spectral | The contract breaks the [shared style guide](spectral/dbb.yaml) |
| oasdiff | A change breaks consumers without the `breaking-change-approved` label |
| deprecations | An operation is deprecated with no dated register entry, **or has passed its sunset date and is still served** |
| schemathesis | The service does something its contract does not describe |
| gitleaks | A secret reaches a commit |
| task parity | `Makefile` and `make.ps1` have drifted |

The sunset rule is worth copying anywhere: on the promised date the build goes red until
the operation is gone. See [ADR 0005](repos/golden-rest-python/docs/adr/0005-deprecation-as-a-build-gate.md).

### The plan documents

Docs 01 and 02 are implemented; the rest are still plans.

1. [`docs/00-decisions.md`](docs/00-decisions.md): the eight choices, decided.
2. [`docs/01-shared-conventions.md`](docs/01-shared-conventions.md): what is identical across the repos. Built as `packages/integration-platform/` + shared tooling.
3. [`docs/02-repo-rest.md`](docs/02-repo-rest.md): REST repo. Built as `repos/golden-rest-python/`.
4. [`docs/03-repo-graphql.md`](docs/03-repo-graphql.md): GraphQL repo.
5. [`docs/04-repo-etl.md`](docs/04-repo-etl.md): ETL/ELT repo.
6. [`docs/05-shared-platform.md`](docs/05-shared-platform.md): shared library / IaC / CI modules.
7. [`docs/06-build-sequence.md`](docs/06-build-sequence.md): build order, phases, hours.
8. [`docs/07-lab-branches.md`](docs/07-lab-branches.md): how the repos become labs without forking the content.
9. [`docs/08-definition-of-done.md`](docs/08-definition-of-done.md): per-repo acceptance checklist.

All golden repos model the same sample domain (`Customer`, `Order`, `OrderLine`, `Product`),
so one set of seed data and fixtures serves all of them.

### Ground rules for the golden repos

- **Python 3.12**, `uv`, `ruff` + `mypy --strict` in CI.
- **The contract is a file in the repo** (`openapi.yaml`, `schema.graphql`,
  `contracts/*.yaml`), checked in and diffed on every PR.
- **No secrets, ever.** Managed identity + Key Vault only; gitleaks fails the build.
- **Everything emits a correlation ID** that survives every hop.
- **`make dev` runs locally** with no Azure subscription.
- **The README is tested**: a CI job runs the quickstart on a clean runner.

### Status

The shared platform package and the REST golden repo are built and gated: lint, types,
unit and contract tests, contract freshness, the deprecation gate, task-runner parity and an
end-to-end auth round trip are verified locally. The integration suite (Docker), `spectral`
and `oasdiff`, the image build and Trivy scan, and Terraform validation run in CI only.

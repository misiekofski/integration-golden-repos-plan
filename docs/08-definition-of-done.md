# Definition of done

A repo is done when a new project created from it is compliant **without the new team doing
anything**. Not when the code works.

---

## Universal checklist (all three repos)

- [ ] `Use this template` → `scripts/rename.ps1` → `make dev` works on a clean Windows
      machine in under 10 minutes, verified by someone who did not build it.
- [ ] `make test` green: unit, integration, contract.
- [ ] `mypy --strict` and `ruff` clean.
- [ ] Contract artifact committed, and CI fails if it is stale.
- [ ] Breaking-change gate demonstrated red on a real PR.
- [ ] `gitleaks` clean; zero secrets in code, YAML, or Terraform.
- [ ] `DefaultAzureCredential` only — no connection strings or keys anywhere.
- [ ] Every log line carries `correlation_id`; every request produces a trace.
- [ ] Terraform `plan` clean from zero; `apply` creates a working environment; teardown works.
- [ ] One dashboard and one alert rule, defined in Terraform, in the repo.
- [ ] README sections 2 and 5 executed by a scheduled CI job.
- [ ] ADRs exist for the decisions in [`00-decisions.md`](00-decisions.md) that affect this repo.
- [ ] Runbook answers: what alerts exist, what each means, first three things to check.
- [ ] CODEOWNERS, PR template, ownership and SLA recorded in the catalog entry.

## Per repo

**REST** — cursor pagination with `nextCursor`; all errors are `application/problem+json`
with a stable `code`; deprecation headers emitted and `deprecations.yaml` enforced; k6 run
showing p95 under the stated SLO; the async-callback endpoint delivers a signed webhook with retry.

**GraphQL** — SDL exported and committed; N+1 budget test in CI; cost limit rejects an
over-budget query with a readable reason; persisted-query allowlist enforced in the prod
profile; introspection off in prod; metrics keyed by operation name; field-level
authorisation test passes.

**ETL** — data contracts generate the Pandera schemas; bad rows quarantine and block
downstream; replay job clears quarantine; `test_rerunning_a_partition_is_a_no_op` passes;
all three schema-evolution cases classified correctly; smoke pipeline green-on-merge; one
trace spans REST → pipeline → serving store.

---

## Traceability to the training success criteria

| Success criterion | Satisfied by | Measured how |
|---|---|---|
| 1. ≥70% of new repos from the Golden Repo | templates + `rename.ps1` + README section 9 | count repos with the template marker, 8 weeks after |
| 2. Contract gates on ≥80% of pipelines; breaking changes fail | reusable CI workflows ([`05`](05-shared-platform.md)) | query which repos call the reusable workflow |
| 3. 100% managed identity / Key Vault; 0 hard-coded secrets | `credentials.py` + gitleaks gate | org-wide secret scan; baseline taken **before** training |
| 4. 100% emit correlation IDs; dashboard + alert; p95 SLO | `correlation.py` + Terraform observability module | App Insights query for the field; dashboard inventory |
| 5. Contract tests; DQ pass ≥90%; smoke green-on-merge | Schemathesis, persisted-query replay, Dagster asset checks | pipeline run history; quality-check pass rate |

Criterion 3 needs its baseline scan run **before** the training, or there is nothing to
compare against in 8 weeks. It takes an hour. It is the one most often forgotten.

---

## If the date moves in

Cut in this order. The first four lose capability but not credibility; past that the
programme starts failing its own objectives.

1. Streaming source in the ETL repo → keep batch, demo streaming (−6h)
2. APIM in front of the REST service → direct ACA ingress (−4h)
3. Catalog renderer → YAML files only, no static site (−4h)
4. The `/v2/` stub and webhook endpoint → discuss instead of build (−6h)
5. GraphQL response caching → persisted queries only (−4h)
6. Postgres → SQLite locally + a managed store in Azure (−5h, but weakens the integration tests)

**Do not cut:** Phase 3 (observability and correlation IDs), Phase 4 (platform extraction),
the breaking-change gates, the N+1 query-count test, quarantine + replay, or Phase 9
(lab branches and rehearsal). Each of those is load-bearing for a stated learning objective
or for the plan's durability.

---

## Reconciling with the 317h programme estimate

| | Hours |
|---|---|
| Repo work, Phases 0–9 ([`06`](06-build-sequence.md)) | 195 |
| Slides and theory (~5h airtime) | 18 |
| Participant environment, pre-work, setup validation | 16 |
| Standards docs, governance templates, diagrams | 20 |
| Full 3-day dry run and re-timing | 20 |
| Assessment, baselines, measurement plan, feedback | 10 |
| DBB tailoring and contingency | 20 |
| Curriculum design and agenda | 14 |
| Lab authoring beyond the branch mechanics | 4 |
| **Total** | **317** |

Delivery (24 contact hours, support, follow-up) is a further ~40h on top.

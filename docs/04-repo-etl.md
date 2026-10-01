# Repo 3 — `golden-etl-python`

Orchestrated, observable, quality-gated data movement. Backs the **Module 3** lab, which is
also where the three days are tied together: this pipeline ingests from the Module 1 REST
API and publishes a read model the Module 2 GraphQL service serves.

**Estimated effort: 35h** — the largest of the three, mostly because data quality and
schema evolution need real, working machinery to be credible.

---

## Stack

Dagster (software-defined assets) · Polars or DuckDB for transforms · ADLS Gen2
(bronze / silver / gold) · Postgres as the serving store · Pandera for data contracts ·
Azure Container Apps for the Dagster deployment · Azure Functions for blob-triggered ingest.

See [D3](00-decisions.md#d3-orchestrator-for-etl-dagster-azure-data-factory-or-managed-airflow)
for the orchestrator rationale and the ADF fallback.

---

## Tree

```
golden-etl-python/
├── contracts/
│   ├── orders.v1.data-contract.yaml      # schema, SLA, owner, quality rules, PII tags
│   ├── customers.v1.data-contract.yaml
│   └── products.v1.data-contract.yaml
├── src/orders_pipeline/
│   ├── definitions.py                    # Dagster Definitions: assets, jobs, schedules, sensors
│   ├── assets/
│   │   ├── bronze.py                     # raw landing, append-only, source-shaped
│   │   ├── silver.py                     # conformed, deduplicated, typed
│   │   └── gold.py                       # the read model GraphQL serves
│   ├── sources/
│   │   ├── rest_source.py                # incremental pull from the Module 1 API
│   │   ├── blob_source.py                # file drop ingest
│   │   └── stream_source.py              # Event Hubs / Service Bus consumer
│   ├── quality/
│   │   ├── schemas.py                    # Pandera models generated from data contracts
│   │   ├── checks.py                     # Dagster asset checks: volume, freshness, nulls, drift
│   │   └── quarantine.py                 # rejected-row routing + dead-letter envelope
│   ├── evolution.py                      # schema-change detection and compatibility rules
│   ├── io_managers.py                    # ADLS + Postgres IO managers
│   └── observability.py                  # shared platform wiring + trace continuation
├── tests/
│   ├── unit/
│   ├── integration/                      # Azurite + Postgres via testcontainers
│   └── data/                             # golden-file transform tests, bad-data fixtures
├── infra/
└── .github/workflows/ci.yaml
```

---

## The parts worth building carefully

### Data contracts that do something

A data contract that is only a YAML file is a slide. Here, `contracts/orders.v1.data-contract.yaml`
declares fields, types, nullability, ranges, uniqueness, freshness SLA, owner, and PII
classification — and then:

- `quality/schemas.py` **generates the Pandera schema from it**, so validation cannot drift
  from the contract.
- CI validates every contract file against a JSON Schema and runs a field-level
  compatibility check against `main` — adding a required field is breaking, widening a type
  is not, and the build enforces the distinction.
- The contract's owner and SLA feed the catalog entry (see governance, below).

The generation step is the idea worth teaching. Budget ~8h for it; it is the module's
centrepiece.

### Quality checks, quarantine, and alerting

- Validation runs **at ingestion** (bronze → silver), not at the end.
- Failing rows are quarantined with a dead-letter envelope: the row, the rule that failed,
  the run ID, the correlation ID, and a replay handle. A `replay_quarantine` job re-processes
  them after a fix — participants should actually do this in the lab.
- Dagster asset checks cover the four that catch real incidents: **row-count anomaly**
  (vs. trailing median), **freshness**, **null-rate drift**, and **distribution drift** on a
  key numeric column.
- A check failure blocks downstream assets rather than silently publishing bad gold data.
  This is the behaviour difference between "we have data quality" and "we have a dashboard
  nobody reads".
- One alert rule, in Terraform, fires on quarantine rate above threshold.

### Idempotency and incremental loads

- Every asset is idempotent on `(partition_key, run)` — re-running yesterday produces the
  same result, and a test asserts it by running twice and diffing.
- Daily partitions; incremental pull by high-water mark with overlap window and late-arrival
  handling.
- Merge/upsert into the serving store with a deterministic business key, never
  `DELETE` + `INSERT`.

Idempotency gets talked about constantly and demonstrated rarely. A test named
`test_rerunning_a_partition_is_a_no_op` is worth a lot.

### Schema evolution

A deliberate scenario in the repo: the upstream REST API adds a field, renames another, and
changes a type. `evolution.py` detects the change against the contract and classifies it
(compatible / requires-migration / breaking), then either auto-evolves the bronze schema or
fails the run with a clear message. The lab triggers all three cases.

### Batch *and* streaming, with an honest comparison

The same `Order` data flows two ways: a daily batch partition and a Service Bus / Event Hubs
consumer writing micro-batches. The repo contains a short, opinionated
`docs/batch-vs-streaming.md` comparing cost, latency, complexity and failure modes on
*these two concrete implementations* — not in the abstract. Participants run both and look
at the numbers.

### Lineage and run history

Dagster gives the asset graph and run history for free. The repo adds:

- Asset metadata on every materialisation: row counts, quarantine counts, source high-water
  mark, duration, upstream run IDs.
- **Trace continuation** — the `traceparent` from the REST call that produced a record is
  carried in blob metadata / message properties and resumed by the pipeline, so one trace
  spans API → pipeline → serving store. This is the Day 3 "aha" and the proof of the
  observability objective. Build it in the platform package in phase 1 so it is ready here.

---

## CI gates

1. lint / types / secrets scan
2. unit tests, including transform golden-file tests
3. **data-contract validation** — every YAML valid against the meta-schema
4. **data-contract compatibility** vs `main` — breaking field changes fail
5. integration tests on Azurite + Postgres
6. a **smoke pipeline run** against seeded fixtures, asserting quality checks pass and
   quarantine is empty — green-on-merge, which is success criterion #5
7. image build + scan, Terraform plan
8. on `main`: deploy, run the smoke job in the target environment

---

## Governance and catalog

The lightest thing that is not a lie: a `catalog/` directory of YAML entries (one per API,
GraphQL schema, and pipeline) with owner, SLA, dependencies, contract link and environment
URLs, rendered to a static site by CI and published to Pages. All three repos contribute
their entry; the ETL repo owns the renderer.

This is ~6h and satisfies "minimal API and integration catalog" without a procurement cycle
for a catalog product. If the org already has one (API Connect's portal, Purview), replace
the renderer with a push to it and keep the YAML.

---

## Module 3 lab, mapped to this repo

1. Run the pipeline locally; inspect the asset graph and a materialisation's metadata.
2. Add a `Product` asset and its data contract; see the Pandera schema generate.
3. Feed in the provided bad-data fixture; watch rows quarantine and the downstream asset block.
4. Fix the rule, replay the quarantine, see the run go green.
5. Add a CI gate: a breaking data-contract change fails the build.
6. Follow one correlation ID from the REST POST through the pipeline to the GraphQL response.

Step 6 is the closing demonstration of the whole three days. Rehearse it.

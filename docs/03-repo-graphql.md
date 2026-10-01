# Repo 2 — `golden-graphql-python`

A GraphQL service over the same domain, built to be secure, observable and *fast* — which
in GraphQL means "does not quietly issue 400 database queries".

**Estimated effort: 30h.** Build second, after the platform package exists, so the auth,
logging and tracing code is imported rather than rewritten.

---

## What it demonstrates

Domain-aligned schema design, resolver and DataLoader patterns, query cost limits, caching,
schema evolution governance, and the observability story applied to a protocol where the
usual HTTP-status-based monitoring tells you nothing.

## Stack

Strawberry GraphQL on FastAPI (ASGI) · Postgres · same Entra ID setup · Redis for
persisted-query and response caching · Azure Container Apps.

See [D4](00-decisions.md#d4-graphql-library-strawberry-or-ariadne) for why Strawberry with
an exported, committed SDL rather than Ariadne.

---

## Tree

```
golden-graphql-python/
├── contracts/
│   ├── schema.graphql               # exported from code, committed, diffed in CI
│   └── persisted/                   # allowlisted operations, hash → document
├── src/orders_graph/
│   ├── main.py
│   ├── schema/
│   │   ├── types/                   # Customer, Order, OrderLine, Product
│   │   ├── queries.py
│   │   ├── mutations.py             # payload-type pattern, typed error unions
│   │   ├── scalars.py               # DateTime, Money, opaque Cursor
│   │   └── relay.py                 # Node, Connection, Edge, PageInfo
│   ├── loaders/                     # one DataLoader per batchable edge
│   ├── resolvers/
│   ├── extensions/
│   │   ├── cost.py                  # query cost analysis + limit
│   │   ├── depth.py                 # max depth
│   │   ├── tracing.py               # span per resolver, correlation ID
│   │   └── persisted.py             # APQ / allowlist enforcement
│   ├── security.py                  # field-level authorisation
│   └── errors.py                    # extensions.code, no internal leakage
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── contract/                    # persisted operations must keep working
│   └── performance/                 # N+1 regression tests — see below
├── infra/
└── .github/workflows/ci.yaml
```

---

## The parts worth building carefully

### DataLoader, and a test that proves it works

The N+1 problem is the centre of Module 2, and the only honest way to teach it is to make it
**measurable**. Build a pytest fixture that counts SQL statements issued during a query:

```python
async def test_orders_with_customers_is_not_n_plus_1(gql, query_counter):
    await gql(QUERY_50_ORDERS_WITH_CUSTOMER)
    assert query_counter.count <= 3     # orders, customers batch, lines batch
```

Then a lab step where the participant removes the loader, watches the count jump to 50+,
and puts it back. That single test does more teaching than an hour of slides, and it is a
pattern the team can take into real services. Build it well; it is ~6h of the 30.

### Schema design, deliberately

The schema is **not** generated from the database models — that is the current-state
anti-pattern the training exists to fix, so the repo must not demonstrate it.

- Relay-style connections for every list edge; opaque cursors.
- Mutations follow the payload pattern: `createOrder(input: CreateOrderInput!): CreateOrderPayload!`
  where the payload is a union of success and typed domain errors. Errors that a client can
  act on belong in the schema, not in the top-level `errors` array.
- Nullability is argued for, not defaulted. Add an ADR on it.
- One intentionally *bad* type is kept in `docs/anti-patterns.md` with an explanation —
  participants critique it in the first 20 minutes of Module 2.

### Cost limits and caching

- Static query cost analysis with per-field weights and a configurable budget; rejection
  returns `QUERY_TOO_EXPENSIVE` with the computed cost, so the client can see why.
- Max depth and max aliases, to blunt the obvious abuse shapes.
- Introspection disabled in production, enabled in dev — with the trade-off documented.
- Automatic Persisted Queries over Redis, and an **allowlist** mode for production where
  only operations committed under `contracts/persisted/` are accepted. This is simultaneously
  a security control, a performance win, and a governance mechanism — it is the most
  under-appreciated idea in the module.
- Response caching with per-type TTL and cache hints; the lab shows why naive whole-response
  caching is wrong when authorisation is field-level.

### Authorisation at field level

Scope checks on sensitive fields via a Strawberry permission class, not a blanket check at
the endpoint. A test asserts that a token missing `orders.read.financials` gets `null` plus
a typed error on the cost fields while the rest of the query still resolves — the behaviour
that actually makes GraphQL authorisation hard, shown rather than described.

### Observability for GraphQL

Everything is `200 OK`, so default HTTP dashboards are useless. The repo ships:

- A span per resolver, with the operation name on the root span.
- Metrics keyed by **operation name**, not by route: rate, error rate, duration, plus
  resolver-level duration for the slowest fields.
- The `errors` array exported as a metric by `extensions.code`.
- A dashboard that makes "which operation got slow" answerable in one click.

---

## CI gates

As for REST, with these substitutions:

4. **Schema freshness** — `strawberry export-schema` → `git diff --exit-code`
5. `graphql-schema-linter` (naming, descriptions required, deprecation reasons required)
6. **`graphql-inspector diff`** against `main` → breaking changes fail
8. Replay every operation in `contracts/persisted/` against the running service
9. **N+1 budget test** runs in CI as a performance gate, not just a local nicety

Gate 9 is unusual and worth keeping — it turns a performance lesson into a standing guarantee.

---

## Federation

Out of scope for the build; covered as a 20-minute walkthrough. The repo contains
`docs/federation.md` sketching how `Order` and `Customer` would split into two subgraphs
behind a gateway, and what that implies for ownership and entity resolution. Building a
real federated setup adds ~20h and does not fit a 3-day course.

---

## Module 2 lab, mapped to this repo

1. Critique the anti-pattern type; propose a better shape.
2. Add a `Product` type, a query, and a mutation with the payload/typed-error pattern.
3. Implement the resolver naively, run the query-count test, watch it fail.
4. Add a DataLoader, watch it pass.
5. Add a cost weight to the new field; find the budget by writing a query that gets rejected.
6. Find the correlation ID for a failing operation in the traces and explain the failure.

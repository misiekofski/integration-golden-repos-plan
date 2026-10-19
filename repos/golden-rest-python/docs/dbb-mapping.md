# How this maps to the DBB platform

Decision D7: **demo, don't lab.** The labs run against this service directly and
against open, locally-runnable equivalents, because a lab that needs a licensed
product is a lab that half the room cannot do. Each module gets a 20-minute segment
showing the real product, and this document is the delta — what changes when the
same service sits behind API Connect, publishes to Solace, or is monitored by New
Relic.

The useful property is how little changes. If adopting a platform product required
rewriting the service, the service was wrong.

---

## IBM API Connect

The gateway sits in front; the service does not change.

| What the service does | What API Connect does | Delta |
|---|---|---|
| Validates the JWT itself (`security.py`) | Can validate at the gateway | Keep both. Defence in depth, and the service must still work when called from inside the network. |
| Returns RFC 9457 Problem Details | Generates its own error envelope on gateway-level rejections | **This is the one that bites.** See below. |
| Publishes `contracts/openapi.yaml` | Imports an OpenAPI document as the product definition | None — the committed contract is the input. |
| Rate limits: not implemented | Plan-based rate limiting | Drop our `RATE_LIMITED` code? No: keep it, so the taxonomy is complete when the service is called directly. |

**The error-envelope mismatch.** A gateway rejection (bad token, over quota, payload
too large) never reaches the service, so it never gets our envelope. A consumer then
sees two different error shapes depending on *where* the request failed, which is
exactly the inconsistency the taxonomy exists to prevent.

Fix it with a gateway error policy that reshapes to Problem Details:

```yaml
# API Connect assembly — error handler
- gatewayscript:
    version: 2.0.0
    title: problem-details-error
    source: |
      var ctx = context;
      var status = ctx.get('message.status.code');
      var codes = { 401: 'UNAUTHENTICATED', 403: 'FORBIDDEN',
                    429: 'RATE_LIMITED', 413: 'PAYLOAD_TOO_LARGE' };
      ctx.set('message.body', {
        type: 'https://errors.dbb.example/integration/' +
              (codes[status] || 'internal-error').toLowerCase().replace(/_/g, '-'),
        title: ctx.get('message.status.reason'),
        status: status,
        code: codes[status] || 'INTERNAL_ERROR',
        correlationId: ctx.get('request.headers.x-correlation-id') || ctx.get('message.headers.x-global-transaction-id')
      });
      ctx.set('message.headers.Content-Type', 'application/problem+json');
```

**Correlation.** API Connect generates `X-Global-Transaction-ID`. Map it onto
`X-Correlation-Id` on the way in, or the gateway's view and ours are two unrelated
IDs for one request:

```yaml
- set-variable:
    actions:
      - set: message.headers.X-Correlation-Id
        value: $(request.headers.x-global-transaction-id)
```

**Payload budget.** 1 MB, enforced at the gateway. Our `PAYLOAD_TOO_LARGE` code
exists for it; the limit is noted in the OpenAPI `info.description` so a consumer
finds it in the contract rather than in production.

---

## Solace Event Mesh / EDM

The webhook in `exports.py` is the HTTP-shaped version of what becomes an event
publication. The envelope is already right — `eventId`, `eventType`, `occurredAt`,
`correlationId`, `data` — which is the part worth getting right in advance.

**Topic naming.** Solace topics are hierarchical and the hierarchy is the
subscription grammar, so it is worth more thought than it looks:

```
dbb/orders/v1/order/placed/{customerId}
dbb/orders/v1/order/cancelled/{customerId}
dbb/orders/v1/order/exported/{orderId}
│   │      │  │     │         └── the most specific level, for targeted subscriptions
│   │      │  │     └── past-tense verb: an event is a thing that happened
│   │      │  └── noun, singular
│   │      └── major version — the same version as the REST API, deliberately
│   └── the owning domain
└── organisation root
```

Put the version high in the tree. A subscriber to `dbb/orders/v1/>` keeps working
when v2 appears alongside; one subscribed to `dbb/orders/>` gets both and breaks.

**Trace propagation.** What `inject_context()` writes into HTTP headers goes into
Solace user properties instead, under the same names. One line changes:

```python
message.user_properties = inject_context({})  # instead of headers=inject_context({})
```

That is the whole reason the carrier helpers take a plain mapping.

**Latency budget.** Publish must not be on the request path. Today the webhook is
fired as a background task after the response; with Solace it becomes an outbox row
plus a publisher, which is also what fixes the delivery-durability gap in
[ADR 0004](adr/0004-async-exports.md). The two problems have one answer.

---

## Boomi

Boomi integrates *with* this service; nothing in the repo changes.

- **Connector**: the HTTP Client connector, configured from `contracts/openapi.yaml`.
  Import the contract rather than hand-building the profile — the whole point of
  having the contract is that downstream tools read it.
- **Auth**: OAuth 2.0 client credentials against Entra ID. One app registration per
  Boomi process, not one shared across all of them, so a leaked credential has a
  blast radius and an owner.
- **Pagination**: Boomi's "retrieve all" patterns default to offset. Use the cursor:
  map `pageInfo.nextCursor` into the next request's `cursor` parameter. Offset
  paging over a collection that is being written to will silently skip records, and
  that failure is invisible until someone reconciles.
- **Errors**: branch on `code`, never on `title` or `detail` — those are prose and
  may be reworded. `code` is the stable contract.

---

## New Relic

The service exports OTLP. It does not know or care what is on the other end.

```yaml
# otel-collector config — swap the exporter, change nothing in the service
exporters:
  otlphttp/newrelic:
    endpoint: https://otlp.eu01.nr-data.net
    headers:
      api-key: ${env:NEW_RELIC_LICENSE_KEY}   # from Key Vault, never in the repo

service:
  pipelines:
    traces:
      receivers: [otlp]
      processors: [batch]
      exporters: [otlphttp/newrelic, azuremonitor]   # both, during a migration
```

This is the argument for running a Collector at all rather than exporting straight
to a vendor from the application: the vendor becomes a deployment decision instead
of a code change, and a migration can run both for a fortnight.

**Field mapping.** Our `correlation_id` is a custom attribute in New Relic. Add it
to the facet list, or the "find everything for this request" workflow in the runbook
does not work there.

---

## What stays ours regardless of platform

Worth saying explicitly, because it is the thing that survives a platform migration:

- The **error taxonomy**. Gateways reshape the envelope; the codes are ours.
- The **contract** as a reviewed file, and the CI gates around it.
- The **correlation ID** flowing end to end, whatever the transport calls it.
- The **domain model**, which has no idea any of this exists.

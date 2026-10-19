# Architecture

One diagram, five bullets. Doc 01 §8 asks for exactly that, and the limit is the
useful part: an architecture document nobody can hold in their head is one nobody
reads twice.

## Containers

```mermaid
flowchart TB
    client["Consumer<br/><i>service, SDK or curl</i>"]
    entra["Entra ID<br/><i>issues and signs tokens</i>"]

    subgraph azure["Azure resource group"]
        func["Function App<br/><b>orders-api</b><br/><i>FastAPI on the Functions host</i>"]
        pg[("PostgreSQL<br/>Flexible Server<br/><i>Entra auth, no password</i>")]
        kv["Key Vault<br/><i>cursor signing key</i>"]
        appi["Application Insights<br/><i>traces, logs, the dashboard</i>"]
    end

    receiver["Webhook receiver<br/><i>the consumer's endpoint</i>"]

    client -- "HTTPS + Bearer token" --> func
    client -. "client credentials" .-> entra
    func -. "JWKS, cached 10 min" .-> entra
    func -- "managed identity" --> pg
    func -- "managed identity" --> kv
    func -- "OTLP" --> appi
    func -- "signed POST, carries traceparent" --> receiver
```

## The five things worth knowing

1. **The contract is a file, not a side effect.** `contracts/openapi.yaml` is
   generated from the code and committed. CI regenerates it and fails on a diff, so
   the reviewed artifact cannot rot. Breaking changes fail the build unless somebody
   deliberately labels them.

2. **There is no password anywhere.** The Function App reaches Postgres and Key
   Vault as a user-assigned managed identity; GitHub reaches Azure through OIDC
   federation. `terraform plan` output is safe to paste into a PR, and there is no
   credential for anyone to rotate, leak, or forget.

3. **Layers, in one direction only.** `api/` depends on `domain/` and on repository
   *protocols*; `domain/` imports no framework at all; `repositories/` is the only
   place SQL exists. That constraint is what lets the unit tests run the real
   routers in milliseconds against in-memory repositories, with the integration
   suite proving those doubles are faithful.

4. **Every response is traceable.** W3C `traceparent` is the transport,
   `X-Correlation-Id` is the human-readable alias, and both survive the hop into an
   outbound webhook. One trace runs from the consumer's call to the receiver's
   handler — the mechanism Module 3 reuses to join a pipeline run to the request
   that caused it.

5. **One error shape.** Every 4xx and 5xx is RFC 9457 Problem Details with a code
   from the shared taxonomy and the correlation ID, enforced by a test that
   enumerates every failure the service can produce. Nothing returns a bare FastAPI
   default.

## Request path

```mermaid
sequenceDiagram
    autonumber
    participant C as Consumer
    participant M as CorrelationIdMiddleware
    participant A as Auth dependency
    participant R as Router
    participant D as Domain
    participant P as Repository

    C->>M: POST /v1/orders (Bearer token)
    Note over M: Accept X-Correlation-Id if sane,<br/>else derive from traceparent,<br/>else mint one. Bind to the context.
    M->>A: 
    A->>A: Validate signature, iss, aud, exp; check scope
    Note over A: 401 = who are you.<br/>403 = you may not. Different problems.
    A->>R: Principal
    R->>D: Order.create(...)
    Note over D: Rules live here. No framework,<br/>no I/O, frozen entities.
    D->>P: 
    P->>P: One transaction per request
    P-->>C: 201 + Location + ETag + X-Correlation-Id
```

Where it fails, the same path applies: the exception handler renders Problem
Details, the log line carries the code and the correlation ID, and the span is
marked. A caller who phones support quotes one string and we can find everything.

## What is deliberately not here

- **A message broker.** The async export uses `BackgroundTasks`, which dies with
  its worker. That is a known, documented limitation, not an oversight —
  [ADR 0004](adr/0004-async-exports.md) says what to replace it with and why that is
  out of scope for a template.
- **A cache.** Nothing here is slow enough to need one yet, and a cache added before
  there is a measurement is a cache that hides the measurement.
- **A service mesh, a gateway, an API management layer.** APIM goes in front of this
  in a real deployment; the service does not change when it does, which is the test
  of whether it belongs in the repo.

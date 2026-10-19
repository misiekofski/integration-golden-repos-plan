# ADR 0004 — Asynchronous exports use `BackgroundTasks` in the template

- **Status**: Accepted, with a known limitation
- **Date**: 2026-10-01

## Context

`POST /v1/orders/{id}/exports` returns 202 with a status URL and delivers a signed
webhook on completion. Doc 02 asks for this so Module 1's synchronous-versus-
asynchronous discussion has code attached to it rather than slides.

The work has to run somewhere.

## Decision

FastAPI's `BackgroundTasks`, with an in-process job store.

**This is the wrong answer for production, and the repo says so in three places** —
this ADR, the module docstring, and the runbook. It is the right answer for a
template, because the alternative (provisioning Service Bus and a queue-triggered
Function) would bury the *pattern* under the infrastructure needed to host it, and the
pattern is the thing being taught.

## The limitation, precisely

A background task dies with its worker. If the Functions host recycles between the 202
and completion, the job is lost: its status stays `RUNNING` for ever and no webhook is
delivered. No retry, no dead-letter, no visibility.

Nothing about the *client-facing contract* is wrong — 202, a status resource, a signed
callback, `Retry-After` — which is why the pattern is still worth copying. It is the
execution that does not survive contact with production.

## What to replace it with

1. `accept()` writes the job row to Postgres and enqueues a Service Bus message
   carrying `traceparent` in the application properties.
2. A queue-triggered Function — same repo, same deployment, a second trigger in
   `function_app.py` — consumes it, extracts the trace context so the run joins the
   originating request's trace, and performs the export.
3. Service Bus owns retry and dead-lettering. The dead-letter envelope carries the
   error code from the shared taxonomy.
4. The status resource reads the Postgres row, so status survives a restart.

Roughly a day of work, and the first thing a team should do when they use this
template for something real. It is listed in the README's "How to use this as a
template" section for that reason.

## What is *not* a simplification

The delivery contract is production-grade and should be copied as-is:

- HMAC-SHA256 over `{timestamp}.{body}`, with the timestamp inside the signed payload
  so a delivery cannot be replayed.
- Bounded, exponential, jittered retries, and only on 5xx/429/connection errors —
  retrying a 400 is a slow denial of service against the receiver.
- `traceparent` on the outbound request, so the receiver's trace joins ours.
- The signing secret returned exactly once, at registration.

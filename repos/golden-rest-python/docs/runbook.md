# Runbook

What to do at 3am. Written for somebody who did not build this and does not want to
read the source.

**First, always:** get the `correlationId` from the complaint — it is in the
response body and the `X-Correlation-Id` header of every failure. In Application
Insights:

```kusto
union traces, requests, dependencies, exceptions
| where customDimensions.correlation_id == "<paste it here>"
| order by timestamp asc
```

That is the whole request, in order, including the outbound calls. Most incidents
end here.

---

## The error-rate alert fired

> 5xx rate above 1% over 15 minutes.

**What it means.** We are failing, not the caller. 4xx is excluded deliberately.

1. **Which operation?**
   ```kusto
   requests
   | where timestamp > ago(30m) and toint(resultCode) >= 500
   | summarize count() by operation_Name, resultCode
   | order by count_ desc
   ```

2. **Which error code?** Every failure carries one from the shared taxonomy.
   ```kusto
   traces
   | where timestamp > ago(30m) and severityLevel >= 3
   | summarize count() by tostring(customDimensions.code)
   ```

   | Code | Meaning | Usual cause |
   |---|---|---|
   | `INTERNAL_ERROR` | An unhandled exception — a bug | A recent deploy |
   | `UPSTREAM_TIMEOUT` | A dependency did not answer | Postgres, or a webhook receiver |
   | `UPSTREAM_UNAVAILABLE` | A dependency refused | Postgres restarting or out of connections |

3. **Did we just deploy?** Check the Actions history. If the spike starts within
   minutes of a deploy, roll back first and diagnose afterwards:

   ```bash
   az functionapp deployment list-publishing-profiles -n func-ordersapi-dev -g rg-ordersapi-dev
   # or redeploy the previous SHA from the Actions run for that commit
   ```

4. **Is it the database?** `UPSTREAM_*` codes point there.
   ```bash
   az postgres flexible-server show -n psql-ordersapi-dev -g rg-ordersapi-dev --query state
   ```
   Connection exhaustion on a B1ms is the common one: the plan has few connections
   and a Functions host that has scaled out will take them all. Scaling the database
   tier is the real fix; reducing `database_pool_size` is the fast one.

---

## The latency alert fired

> p95 above 500ms over 15 minutes.

1. **Which operation?**
   ```kusto
   requests
   | where timestamp > ago(30m)
   | summarize p95 = percentile(duration, 95), calls = count() by operation_Name
   | order by p95 desc
   ```

2. **Us, or the database?** `dependencies` carries the query time. If the dependency
   p95 moved and ours did not, it is the database.

3. **Cold starts?** On a consumption plan, a long tail after an idle period is a
   cold start, not a regression. `requests | where cloud_RoleInstance != prior` —
   or more simply, check whether the slow requests cluster after quiet periods. The
   fix is an Elastic Premium plan with one always-ready instance
   ([ADR 0001](adr/0001-compute-target.md)); it costs money, which is why dev does
   not have it.

4. **Deep pagination?** If somebody is walking a large collection with `offset`
   instead of `cursor`, latency grows with depth by design. The `cursor` parameter
   exists for exactly this; point them at it.

---

## The build is failing and nobody changed anything

### "contracts/openapi.yaml is stale"

The code and the committed contract disagree. Run `make contract` and commit the
result. This is working as intended — the contract is the reviewed artifact.

### "Operation 'x' passed its sunset date but is still served"

A deprecation reached its sunset. This will happen on a day nobody planned for; it
is the mechanism, not a fault. Two options, both deliberate:

- **Remove the operation.** The right answer if the deprecation was honoured.
- **Move the date** in `contracts/deprecations.yaml`, with a changelog entry and a
  conversation with the consumers who have not migrated.

Do not delete the register entry to make it green.

### "Breaking contract change"

`oasdiff` found a change that breaks existing consumers. Either make it additive
(new field alongside the old, `@deprecated` on the old one), or — if it genuinely
must break — add the `breaking-change-approved` label *and* a deprecations entry.
The label is permanent and visible in the PR, which is the point.

---

## An export is stuck in RUNNING

Known limitation. The job store is in-process, so a Functions host recycle loses the
job ([ADR 0004](adr/0004-async-exports.md)).

**Immediate:** ask the caller to re-request the export. Nothing is corrupted; the
order is untouched.

**If it keeps happening:** the host is recycling often. Check for OOM or for a
consumption plan scaling aggressively. The real fix is the Service Bus replacement
in ADR 0004, which is roughly a day of work.

---

## A webhook receiver says they are not getting deliveries

1. **Are we sending?**
   ```kusto
   traces
   | where message in ("webhook_delivered", "webhook_rejected", "webhook_retrying", "webhook_delivery_exhausted")
   | where timestamp > ago(1h)
   | project timestamp, message, url = tostring(customDimensions.url), status = customDimensions.status
   ```

2. **`webhook_rejected`** means they returned a 4xx and we did not retry — on
   purpose: a 400 means they will never accept it, and retrying is a slow denial of
   service against them. Their endpoint is rejecting the payload; ask what their
   handler logged.

3. **Signature failures** are the most common cause of a silent 400. Their verifier
   must sign `{timestamp}.{body}` — the timestamp is *inside* the signed payload, so
   signing the body alone will never match. `verify_signature()` in
   `src/orders_api/exports.py` is the reference implementation; send it to them.

4. **`webhook_delivery_exhausted`** means they were down for the whole retry window.
   Deliveries are not replayable today; they will need to reconcile through the API.

---

## I need to get into the database

There is no password — authentication is Entra-only, deliberately.

```bash
az login
az account get-access-token --resource-type oss-rdbms --query accessToken -o tsv
# use that as the password
psql "host=psql-ordersapi-dev.postgres.database.azure.com user=id-ordersapi-dev dbname=orders sslmode=require"
```

Your account needs to be an Entra administrator on the server. If it is not, that is
a role assignment in Terraform, not a thing to do by hand in the portal — a manual
grant disappears the next time anyone runs `terraform apply`.

---

## Rolling back

1. Find the Actions run for the last good commit.
2. Re-run its deploy job. The image is tagged by SHA and deploys are by digest, so
   this is exact rather than approximate.
3. **If the rollback crosses a database migration, stop and read it first.** Code
   rolls back; a dropped column does not.

---

## Escalation

| Situation | Who |
|---|---|
| Service down, no obvious cause | `@dbb/integration-platform` on-call |
| Suspected credential leak or auth bypass | `@dbb/platform-security`, **immediately** |
| A breaking contract change already shipped | `@dbb/api-governance` plus the affected consumers |
| Azure platform incident | Check the Service Health blade before escalating anywhere |

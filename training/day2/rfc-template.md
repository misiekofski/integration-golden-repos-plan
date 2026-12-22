# RFC-00X: <title, e.g. "Reliable intake for Parsable events with Storage Queues">

| | |
|---|---|
| Requested by | Task Management (CP/CQ), <name> |
| Decision needed from | AEP (Analytics Enablement Platform), <name> |
| Decision needed by | <date> and why that date |
| Status | Draft / In review / Approved / Rejected |

## 1. Problem (3–5 sentences)

What breaks today, for whom, and how often. Use numbers:
- Failed invocations last 30 days: <n> (New Relic query: <link>)
- Manual re-runs from the ops webapp last 30 days: <n>
- Business impact of one lost event: <e.g. shipment not visible in Parsable, SAP status wrong>

## 2. Proposal

What exactly is requested, as a list someone can implement:
- <resource, SKU, region, resource group>
- <role assignment: identity, role, scope>
- <network: private endpoint yes/no, and why>

Which flows use it first: <list from Lab 5 Part A>.

Direction: <usually Parsable → Functions (webhook intake), where nothing sits in front of the
Functions today. The SAP → Parsable direction already goes through Solace (REST Delivery Point
with redelivery and a dead message queue), so say why this RFC is or isn't about that leg.>

## 3. Options considered

| Option | Solves the problem? | Cost / month | Approval effort | Why not / why |
|---|---|---|---|---|
| Do nothing | | | | |
| Storage Queues (existing account) | | | | |
| Solace queues (TM-owned) | | | | |
| Service Bus | | | | |

## 4. Security

- Authentication: managed identity of <Function App>; no keys, no connection strings.
- Authorization: <role> on <scope>, nothing wider.
- Data: what is in a message (IDs and a Blob reference, no personal data?), retention <days>.

## 5. Operations

- Alerts: <DLQ / poison depth > 0, oldest message age > N min> → <who>.
- Runbook: <link>. Re-run = re-enqueue from the ops webapp.
- Owner: Task Management. AEP is involved only for <…>.

## 6. Rollout and rollback

- Rollout: Dev → Test (Tosca) → Acc → Prod through the pipeline, behind flag `<FEATURE_…>`.
- Rollback: flag off = back to direct processing. Removing the resource: <steps>.

## 7. Cost

<Calculation with their volume, e.g. ~409k executions/month in Prod, messages per execution, price per million operations.>

## 8. Attachments

- IaC PR: <link to the Terraform change in TM's repo, `infra/`>
- Architecture note: `v3-architecture-options.md` §5

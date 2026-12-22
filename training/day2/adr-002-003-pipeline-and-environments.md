# ADR-002: Pipeline and release process for Task Management

- **Status:** Draft (written by the TM team, Day 2)
- **Date:** <!-- fill in -->
- **Deciders:** TM developers, Quality Lead, PO Task Management
- **Consulted:** AEP platform team, Tosca owner, functional leads (CP/CQ)

## Context

<!-- Your findings from Labs 3 and 4, and ADR-001 from Day 1. -->

- Today: one AEP pipeline, triggered by any change in the monorepo, syntax check only, whole-repo
  zip deployed from each environment branch. Releases = merges between env branches.
- Lab 3: one build, same sha256 in four environments; Tosca and approvals as gates; automatic
  rollback by slot swap. Things only AEP can provide: <!-- list from Lab 3 Part D -->
- Lab 4: a feature shipped dark, enabled per plant, disabled in seconds without a deploy.

## Decision

**1. Pipeline**
- [ ] TM-owned multi-stage YAML in TM's own repo (`pipelines/`)
- [ ] Uses an AEP template only if AEP enforces one ("Required template" check on its service connections)
- [ ] Other: ___

**2. Quality gates** (tick what blocks promotion)
- [ ] ruff + pytest (unit + contract tests) on every PR, as a branch policy
- [ ] Tosca regression on Test, result is a gate
- [ ] Smoke test `/_meta/version` after every deploy
- [ ] Approvals: Acc = ___, Prod = ___ (on Azure DevOps Environments, owned by TM's team leader)

**3. Release**
- [ ] Deploy ≠ release: unfinished or unapproved work ships behind a flag
- [ ] Flags: app settings now (`deploy/settings/<env>.json`), App Configuration later (RFC)
- [ ] Every flag has an owner and a removal date; a removal ticket is created with the flag
- [ ] Release notes generated from merged PRs after the Prod stage → Confluence

**4. Hotfix and rollback**
- [ ] Hotfix = PR to `main`, same pipeline, same gates, approvers on call
- [ ] Rollback order: flag off → swap back → redeploy previous build. Never rebuild an old commit.

## Consequences

**Gets better:** <!-- -->

**Gets harder / costs:** <!-- e.g. tests must exist; flag hygiene; approvers must respond fast -->

**First step (the team alone):** <!-- e.g. create the TM repo's pipeline with pytest and ruff -->

---

# ADR-003: Environment strategy

- **Status:** Draft (Day 2)
- **Deciders:** TM developers, PO Task Management
- **Consulted:** AEP platform team

## Context

- Four environments on two subscriptions (Dev/Test on HEI-AEP-NGSC02-1, Acc/Prod on HEI-AEP-PGSC02-1).
- Dev is "dead" (not used for testing), but New Relic shows ~175k executions/month there.
- Tosca runs on Test. Business acceptance on Acc.

## Decision

For each environment, write what it is **for**, who uses it, and what would be lost without it:

| Env | Purpose | Used by | Without it | Keep / repurpose / retire |
|---|---|---|---|---|
| Dev | | | | |
| Test | | | | |
| Acc | | | | |
| Prod | | | | |

Options for Dev (from `v3-training.md` §1 T10):
- [ ] Retire it, and replace with local runs (Azurite + stubs) and per-PR checks
- [ ] Repurpose it as an integration sandbox with recorded Parsable/SAP payloads
- [ ] Keep it, but stop the timers that cause the 175k executions/month

## Consequences

**Cost and noise saved:** <!-- -->

**Asks to AEP:** <!-- e.g. sandbox resource group for experiments; budget alerts -->

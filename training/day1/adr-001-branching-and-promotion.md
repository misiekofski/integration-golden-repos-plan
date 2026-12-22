# ADR-001: Branching and promotion model for Task Management

- **Status:** Draft (written by the TM team, Day 1)
- **Date:** <!-- fill in -->
- **Deciders:** TM developers, Quality Lead, PO Task Management
- **Consulted:** AEP platform team, functional leads (CP/CQ)

## Context

<!-- Use your own numbers from Lab 0 and your findings from Labs 1–2. Keep it factual. -->

- Today: long-lived branches `taskmanagement/{development,test,acceptance,release}` + `main`,
  one per environment. Promotion is "selective" (cherry-picks). Hotfixes flow backwards through
  4 branches.
- Measured (Lab 0): lead time ___ days, flow efficiency ___ %, ___ hand-offs, ___ rework steps.
- Observed (Lab 1): ___ SHAs per change. Hotfix missing in ___. Test ≠ Prod code: yes / no.
- Observed (Lab 2): package = whole monorepo (___ MB, ___ files from other teams), no version.
- What the branches are *for*: seeing the code per environment, holding back unapproved
  features, matching the hand-off chain (dev → Tosca → business → release).

## Decision

<!-- Tick one option per question, or write your own. Record WHY in one line each. -->

**1. Branching**
- [ ] A. Keep environment branches, add automation around them
- [ ] B. Trunk-based: `main` + short-lived branches (< 2 days), PR into main
- [ ] C. Trunk + short-lived release branches cut from a tag, only for hotfixing a release

**2. Holding back unapproved work**
- [ ] A. Cherry-pick selectively (today)
- [ ] B. Feature flags (app settings now, App Configuration later). Each flag has an owner and a removal date.

**3. Promotion**
- [ ] A. Rebuild from each environment branch
- [ ] B. Build once per commit on main, promote the same artifact Dev → Test → Acc → Prod

**4. "What runs where"**
- [ ] `version.json` in the artifact + `GET /api/_meta/version`
- [ ] Pipeline moves `env/<name>` tags
- [ ] Azure DevOps Environments history
- [ ] `service.version` on telemetry (Day 3)

**5. Hotfix path**
- [ ] Fix on main → promote through all stages with fast approvals
- [ ] If main is not releasable: branch from `env/prod`, promote that artifact, merge into main (one direction)

## Consequences

**Gets better:** <!-- e.g. no back-merges; Test runs Prod's code; one SHA per change -->

**Gets harder / costs:** <!-- e.g. flag discipline; tests must exist before merge; TM now runs its own repo and pipeline -->

**First step that needs no approval:** <!-- e.g. freeze taskmanagement/development and test for new work -->

## Asks to AEP

| # | Ask | Why | Owner on our side |
|---|---|---|---|
Decided: TM gets its own repo outside AEP's monorepo; AEP creates it in its Azure DevOps
organization. If TM gets admin rights on that repo **[TO CONFIRM]**, branch policies on `main`
and the permission to move `refs/tags/env/*` are TM's own settings. If not, add them as asks.

| # | Ask | Why | Owner on our side |
|---|---|---|---|
| 1 | Create the TM repo in AEP's Azure DevOps organization, with admin rights for TM **[TO CONFIRM]** | TM owns its branch policies and permissions | |
| 2 | Authorize TM's pipeline on the service connections, Environments and agent pool | TM's pipeline deploys to AEP's Function Apps without secrets | |
| 3 | Azure DevOps Environments + approvals for Acc and Prod | approvals replace branches | |
| 4 | Remove TM from AEP's pipeline after the migration | one path to Prod, not two | |
| 5 | <!-- yours --> | | |

Migration: split `taskmanagement/` into the new repo with its history (`git subtree split` or
`git filter-repo`), freeze the old folder, then ask 4.

## Revisit when

- after 6 weeks of trunk (compare DORA numbers with the Lab 0 baseline), or
- if a regulatory or audit requirement needs a per-environment code snapshot (tags + artifact
  digests probably already satisfy it; check with the auditor).

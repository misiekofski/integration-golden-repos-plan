# Lab 3: Build once, promote many (2 h, in pairs)

**Goal:** replace "one branch per environment" with one pipeline that builds the TM artifact
**once** and promotes the same bytes Dev → Test → Acc → Prod, with Tosca and approvals as
gates. At the end, `git switch --detach env/acc` and `/api/_meta/version` in Acceptance agree.

**Answers their asks:** "see what code is deployed where", "painful releases", and ADR-001
from Day 1 (branching and promotion) turned into something that runs.

## Setup

Reuse the Day 1 trunk sandbox, or make a fresh one. It stands in for TM's own repository,
outside the AEP (Analytics Enablement Platform) monorepo: TM owns the repo (as admin), the
whole pipeline and, through its team leader, the Environments and approvals. AEP owns the
subscriptions and service connections.

```powershell
$T1 = "$PWD\training\day1\tools"; $T2 = "$PWD\training\day2\tools"
python $T1\sandbox.py create --model trunk ..\tm-lab\day2
```

(`python` not on PATH? Use `uv run --no-project python`, or run `uv python install 3.12 --default` once.)

---

## Part A: design it on paper first (15 min)

Draw the pipeline on a sheet before writing YAML. For each stage write down:

| Stage | Runs when | Gate before it | Who approves | Subscription / service connection | Evidence it worked |
|---|---|---|---|---|---|
| Validate | | | | | |
| Build | | | | | |
| Dev | | | | | |
| Test | | | | | |
| Acc | | | | | |
| Prod | | | | | |

Questions to settle as a pair:
1. What exactly is "the artifact"? What's in it, what isn't? (Lab 2.)
2. Which stage is allowed to build? Which stages must never build?
3. Where does "what runs in Acceptance?" get answered after this pipeline? (Three places.)
4. A hotfix: which stages does it skip? (Trick question. Compare your answer with Part C.)

## Part B: write the YAML (45 min)

Files in [`pipelines/`](pipelines/):

| File | What it is |
|---|---|
| `azure-pipelines.starter.yml` | Your starting point. Six TODOs. |
| `templates/deploy-function.yml` | Done. Deploys one artifact to one environment: deploy → settings → smoke test → (slot swap → smoke test → swap back on failure) → Tosca gate → New Relic marker → move `env/<name>` tag. **Read it first.** |
| `ci/smoke.sh` | Done. Calls `/api/_meta/version` and compares the SHA. |
| `azure-pipelines.yml` | The reference solution. Look after you've tried. |

Copy them into `pipelines/` at the root of the sandbox repo, where they would live in TM's
repo, and work there (for the real training we create a temporary repo; its name doesn't matter):

```powershell
cd ..\tm-lab\day2
mkdir pipelines
Copy-Item -Recurse ..\..\integration-golden-repos-plan\training\day2\pipelines\* pipelines\
Remove-Item pipelines\azure-pipelines.yml      # no peeking
git add -A ; git commit -qm "Pipeline: starter"
```

Work through TODO 1–6. When done, compare with the solution and discuss each difference:
is yours wrong, or just different?

**Things people usually miss** (check yourself before comparing):

- The Build stage runs for PRs too unless you stop it. A PR must never produce a deployable artifact.
- `pr:` in YAML is ignored by Azure Repos. PR validation is a **branch policy** on `main`.
- Approvals are not YAML. They're **checks on the Azure DevOps Environment** (`tm-acc`,
  `tm-prod`). Whoever owns the Environment owns the gate, for every pipeline that targets it.
- Dependencies are installed **at build time** into `.python_packages`, not by a remote build
  per environment. Otherwise Test and Prod can end up with different library versions.
- Two subscriptions → two service connections, ideally **workload identity federation**
  (no client secret to expire or leak).

## Part C: run it locally (40 min)

`pipeline_local.py` runs the same stages on your laptop. Each environment is a folder that
plays the Function App. Run it from the sandbox folder:

```powershell
python $T2\pipeline_local.py run .
```

**C1. One build, four environments.** It stops at Acc: *waiting for approval by Quality Lead*.

```powershell
python $T2\pipeline_local.py approve . acc
python $T2\pipeline_local.py approve . prod
python $T2\pipeline_local.py status .
python $T1\promote.py status .           # Day 1 view: env/* tags
git switch --detach env/acc ; git switch main
```

`status` shows the same build and the same sha256 in every environment. Only the settings
(feature flags) differ.

**C2. A docs-only change.** Write a runbook and run again:

```powershell
mkdir docs ; Set-Content docs\runbook-sap-timeouts.md "# SAP timeouts"
git add -A ; git commit -qm "Docs: SAP timeout runbook"
python $T2\pipeline_local.py run .
```

The trigger's `paths: exclude` (TODO 1) skips the run: nothing that ships has changed.
Compare with today: in the AEP monorepo, **any** commit, including another team's notebook,
goes into our Prod app with the whole-repo zip. In TM's own repo only TM commits, so other
teams' changes can't trigger it at all.

**C3. Tosca says no.** Make a TM change and let the Test gate fail:

```powershell
(Get-Content tm\sap_sync.py) -replace 'SAP_TIMEOUT_SECONDS = 30','SAP_TIMEOUT_SECONDS = 45' | Set-Content tm\sap_sync.py
git commit -qam "SAP: timeout 45s"
python $T2\pipeline_local.py run . --tosca fail
python $T2\pipeline_local.py status .
```

Dev and Test have the new build. Acc and Prod are untouched. Nobody had to keep a branch "clean".

**C4. Smoke test fails in Prod.** Run it again, approve everything, and break the Prod smoke test:

```powershell
python $T2\pipeline_local.py run . --approve acc,prod --smoke-fail prod
python $T2\pipeline_local.py status .
```

Prod rolls back automatically to the previous build: the same bytes it ran before, no rebuild. In Azure this is the swap back in the template.

**C5. A unit test fails.** Break `tm/quality.py` (for example, change `"LBL"` to `"LABEL"`), commit, run. Nothing is built, nothing is deployed. Revert the commit.

**C6. Hotfix.** Make a one-line fix, commit to `main`, run with `--approve acc,prod`. It's the
same path with the same gates. What's faster is the approvals, not skipping stages. Discuss: what would
make the approvals fast enough that nobody wants a "hotfix bypass"?

## Part D: map it to their reality (20 min, whole group)

TM owns its repo and its pipeline. Fill in what TM still needs from others. It goes into the
AEP asks from Day 1:

| Needed | From whom | Today |
|---|---|---|
| TM's own repo in Azure DevOps (AEP administers the organization) | AEP | |
| Moving the code: history-preserving split of `taskmanagement/` out of the monorepo, then retire the old folder and the AEP pipeline's TM deploy | TM + AEP | |
| Permission for TM's pipeline to use the service connections and agent pool | AEP | |
| Service connections (2 subscriptions), workload identity federation | AEP | |
| Environments `tm-dev`…`tm-prod` with approvals and checks | TM's team leader | |
| Permission for TM's pipeline to deploy to the 4 TM Function Apps only | AEP | |
| Staging slots on Acc/Prod (only on Premium or Dedicated) | AEP | |
| Build-validation branch policy on `main` of TM's repo | TM (repo admin) | |
| "Contribute" on tags for the build service (to move `env/*`) | TM (repo admin) | |
| Variable group linked to Key Vault (New Relic key) | AEP / TM | |
| Tosca trigger from the pipeline (task, CLI or API) | Tosca owner | |
| Infrastructure as code (Terraform) for TM's resources | TM, in its own repo; AEP reviews and approves | |

**With or without slots.** The template is written for Premium/Dedicated: deploy to the
`staging` slot → smoke test → swap → smoke test → swap back on failure. Flex Consumption has no
slots, so there you set `useSlot: false` on the Acc and Prod stages: the template deploys
straight to the app and runs the smoke test. Rollback then means redeploying the previous
artifact: re-run the deploy stage from the previous successful run (`pipeline_local.py rollback`
shows the same idea). The plan can change in either direction (Flex → Dedicated/Premium,
Dedicated → Flex); which one fits is the team's trade-off, recorded in ADR-004.

**Stretch: AEP keeps control without owning TM's pipeline.** The pipeline is TM's, but every
deploy goes through AEP's service connections. Azure DevOps lets the owner of a protected
resource add checks to it, including a **"Required template"** check: a pipeline may use the
service connection only if it extends a template the owner approved. TM's team leader can add
the same kind of checks to TM's Environments. Sketch what AEP would put in such a template
(scans, naming, approved tasks) and what stays TM's. If AEP doesn't use these checks yet, this
is how to show them how they work.

## Debrief questions

1. "Which commit is in Acceptance?" How many ways can you answer it now, and which is the source of truth?
2. What happened to the four `taskmanagement/*` branches, and to the `taskmanagement/` folder
   in the AEP monorepo? What would still need them?
3. Which numbers from Lab 0 (lead time, hand-offs, rework) does this pipeline change, and how much?

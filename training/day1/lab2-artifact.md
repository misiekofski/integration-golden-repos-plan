# Lab 2: What actually happens on deploy (60 min)

**Goal:** see what the current pipeline ships, build a TM-only versioned artifact instead,
and understand how Azure replaces a running Function App. This answers the meeting's open
question: *"check how Azure swaps the whole package"*.

## Part A: what are we shipping? (20 min, hands-on)

Read the AEP pipeline sketch in the sandbox first:

```powershell
cd ..\tm-lab\current
Get-Content aep-platform\pipelines\azure-pipelines.yml       # bash: cat
```

Spot three problems before going on. (Hint: trigger, checks, what gets zipped.)

Then build both packages from production:

```powershell
python $T\build_artifact.py . --ref main
```

| | whole-repo | tm-only |
|---|---|---|
| What's in it | every tracked file in the monorepo | `taskmanagement/` minus tests and deploy settings, plus `version.json` |
| Other teams' code | yes (a 1 MB data file from quality-analytics, other teams' functions) | no |
| `function_app.py` at package root | no: it's under `taskmanagement/` | yes |
| Knows what it is | no | `version.json`: commit SHA, ref, build id |
| Reproducible | n/a | **yes**: run it twice, same SHA-256 |

Discuss:
1. The quality-analytics team changes a notebook on `main`. What happens to **our** Prod app
   with today's pipeline? (Trigger + whole-repo zip.)
2. The Functions host expects `function_app.py` at the root of the package. How does today's
   pipeline get around that? Ask the team. It's in the pre-work questions.
3. Why does a reproducible digest matter? (If you rebuild per environment, you can't prove
   Prod runs what Acceptance approved. If you promote one digest, you can.)

## Part B: the artifact knows what it is (15 min, hands-on)

```powershell
cd ..\trunk                                      # TM's own repo from Lab 1 Part B
python $T\build_artifact.py . --ref env/acc
python $T\build_artifact.py . --ref env/acc      # same digest
python $T\build_artifact.py . --ref main         # different, if main moved on
```

In TM's own repo the two packages are much closer: there are no other teams' files to
leave out. The artifact still differs from "zip the repo": no tests, no deploy settings, no
pipeline files, `function_app.py` at the root, and a `version.json`.

Open the tm-only zip from `..\artifacts\` and read `version.json`. The sandbox Function App
has a `GET /api/_meta/version` route that returns it. Deployed, that one call answers
*"what code runs in Acceptance?"*. With `git switch --detach <git_sha>` you have that exact
code locally.

The full chain that replaces environment branches (details in
`v3-architecture-options.md` §2):

```
build once ─► version.json + app setting GIT_SHA ─► /api/_meta/version
          └─► env/<name> tag moved by the pipeline ─► git switch --detach env/acc
          └─► OTel service.version on every span ─► filter New Relic by version
          └─► Azure DevOps Environment history ─► who deployed what, when, with which work items
```

## Part C: how Azure replaces the package (25 min, trainer-led)

| Mechanism | What happens | Risk | Rollback |
|---|---|---|---|
| **Zip deploy, files extracted** | Package unpacked into `wwwroot`, over the old files. App restarts. | Mixed old/new files while it unpacks. In-flight executions are cut on restart. | Deploy the old zip again (if you still have it) |
| **Run from package** (`WEBSITE_RUN_FROM_PACKAGE`) | Zip mounted read-only as `wwwroot`. The switch to the new zip happens on restart. | Atomic file set, but in-flight executions can still be cut on restart. | Point at the previous package |
| **Deployment slots + swap** (Premium/Dedicated; limited on Consumption ⚠ verify) | Deploy to `staging`, warm it, smoke-test it, swap routing. | Slot-sticky settings must be right. | Swap back (seconds) |
| **Flex Consumption** | Package in a blob container. No slots ⚠ verify rolling-update support | | Redeploy previous package |

⚠ Check the current Microsoft docs before delivery, especially the Linux Consumption
retirement timeline and Flex Consumption deployment features. Ask Heineken for their plan SKU
(pre-work question 6). It decides which row is available to them.

**Their 4 apps × whole-repo zip × restart** means: every deploy to any environment restarts
all ~70 functions, cuts in-flight Parsable/Solace calls, and ships other teams' files. Day 2
fixes it with: TM-only artifact → run-from-package → (slot + smoke test + swap, if the SKU
allows) → automatic rollback.

### Trainer demo (optional, needs a sandbox Function App)

```bash
RG=<sandbox-rg> ; APP=<sandbox-function-app>
python training/day1/tools/build_artifact.py ../tm-lab/trunk --ref env/acc --out ./out
az functionapp config appsettings set -g $RG -n $APP --settings WEBSITE_RUN_FROM_PACKAGE=1
az functionapp deployment source config-zip -g $RG -n $APP --src ./out/tm-only-<sha>.zip --build-remote true
curl "https://$APP.azurewebsites.net/api/_meta/version?code=<function-key>"
# With slots (Premium / Dedicated):
az functionapp deployment slot create -g $RG -n $APP --slot staging
az functionapp deployment source config-zip -g $RG -n $APP --slot staging --src ./out/tm-only-<sha>.zip --build-remote true
az functionapp deployment slot swap -g $RG -n $APP --slot staging --target-slot production
```

⚠ Dry-run these on the demo app the day before. Flags differ between plan types and CLI
versions.

## What you just learned

1. Today's package contains the whole monorepo. It changes when other teams change things, and
   it doesn't know what it is. TM's own repo removes the other teams; the build still decides
   what goes into the package.
2. A TM-only, reproducible, version-stamped artifact is the unit we promote. Its digest is the
   proof that Prod runs what Acceptance approved.
3. How Azure swaps the package determines your deployment risk. Slots or run-from-package +
   smoke tests turn "replace everything and hope" into "switch and switch back".

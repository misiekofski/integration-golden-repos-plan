# Lab 1: Feel it, then fix it (90 min, in pairs)

**Goal:** do the same work (one feature, one release, one hotfix) twice. First on today's
environment-branch model, then on trunk with feature flags. Compare what it cost and what you
can still answer afterwards.

**Learning objective:** the env branches exist to answer "what code runs in which
environment?" (your own branching slide: *"Directly inspect and work with the code for each
environment"*). After this lab you can answer that question better without them.

Two sandboxes, two repo shapes:

- **Part A (today):** a neutral stand-in for the AEP (Analytics Enablement Platform) monorepo.
  `taskmanagement/` is our folder; `aep-platform/`, `quality-analytics/` and
  `connected-planning/` belong to other teams.
- **Part B (target):** TM's own repository, outside the AEP monorepo. The app sits at the repo
  root (`tm/`, `tests/`, `deploy/settings/`), and only TM commits to it. The real repo name
  and layout are not decided yet `[TO CONFIRM: repo name and layout]`.

## Setup (once, from the root of this repo)

```powershell
$T = "$PWD\training\day1\tools"          # bash: T="$PWD/training/day1/tools"
python $T\sandbox.py create --model current ..\tm-lab\current
cd ..\tm-lab\current
python $T\envmap.py .
```

**Before touching anything, read the map.** The sandbox already has history:

| Fact in the map | What happened |
|---|---|
| "SAP timeout 30s" shows `c` in test and acc | Promoted by cherry-pick. 3 SHAs for one change. |
| "Parsable status casing" fix is in prod and acc, **missing in test and dev** | Old hotfix never back-merged. Tosca runs on Test, so **Tosca does not test the code that is in Prod**. |
| "cosmetic defect category" is in dev and test only | CQ feature not approved for the release. It has to be "selectively" kept out. |
| "refactor label batch generator (WIP)" only on dev | Someone's half-done work, sitting on a shared branch. |
| "quality-analytics: raise OEE target" only in prod | Another team committed to `main`. With a whole-repo zip it ships inside **our** app (Lab 2). |

---

## Part A: today's model (40 min)

**The brief from the PO:** *Release 2027.01 contains the SAP timeout and the new plant-code
validation (F1). The cosmetic category is NOT in this release.* After the release, production
reports that label batches lose labels. Fix it (H1).

### A1. Build F1 on a feature branch off development (8 min)

```powershell
git switch -c jdoe/feature/plant-code-validation taskmanagement/development
```

In `taskmanagement/tm/parsable_ingress.py`, add `import re` at the top and append:

```python
PLANT_CODE_PATTERN = re.compile(r"^[A-Z]{2}\d{2}$")


def validated_plant_code(raw: object) -> str:
    """Return the plant code, or raise ValueError if it is not like 'NL01'."""
    code = str(raw or "")
    if not PLANT_CODE_PATTERN.match(code):
        raise ValueError(f"invalid plant code: {code!r}")
    return code
```

```powershell
git commit -am "CP: validate Parsable plant code"
$F1 = git rev-parse HEAD                  # bash: F1=$(git rev-parse HEAD)
git switch taskmanagement/development
git merge --no-ff jdoe/feature/plant-code-validation -m "Merge PR: plant code validation"
```

### A2. Promote F1 to Test and Acceptance, but not the cosmetic category (8 min)

You can't merge development into test: that would carry the cosmetic category and the WIP
refactor. So you cherry-pick, which is what "selective promotion" means in practice.

```powershell
git switch taskmanagement/test ;       git cherry-pick -x $F1
git switch taskmanagement/acceptance ; git cherry-pick -x $F1
```

✍ Write down: how many commits does F1 exist as now?

### A3. Cut the release from the ACC state and ship it (5 min)

```powershell
git switch -C taskmanagement/release taskmanagement/acceptance
git switch main
git merge --no-ff taskmanagement/release -m "Release 2027.01"
```

### A4. Hotfix H1 from production, then back-propagate (15 min)

```powershell
git switch -c mvisser/hotfix/missing-label-batch-generator main
```

Write the failing test first. Add it to `taskmanagement/tests/test_tm.py`:

```python
from tm.sap_sync import generate_label_batch


def test_label_batches_keep_every_label() -> None:
    labels = [f"L{i}" for i in range(51)]
    assert sum(len(b) for b in generate_label_batch(labels)) == 51
```

```powershell
uv run --no-project --with pytest pytest -q taskmanagement/tests    # red
```

Fix `taskmanagement/tm/sap_sync.py`: `range(0, len(labels) - 1, batch_size)` →
`range(0, len(labels), batch_size)`. Run the tests again (green), then:

```powershell
git commit -am "Hotfix: label batch generator drops the last label"
$H1 = git rev-parse HEAD
git switch main ; git merge --no-ff mvisser/hotfix/missing-label-batch-generator -m "Merge hotfix"
# The documented hotfix flow: main -> ACC -> QA/Test -> Dev
git switch taskmanagement/acceptance ;  git cherry-pick -x $H1
git switch taskmanagement/test ;        git cherry-pick -x $H1
git switch taskmanagement/development ; git cherry-pick -x $H1     # conflict!
```

Development has a WIP refactor of the same function. You have two choices, and both are
realistic:
- resolve it properly (keep the loop, fix the range), then `git add -A` and
  `git cherry-pick --continue`; or
- `git cherry-pick --abort` and write "do it later" on a sticky note. **Most teams, at 17:30,
  pick this one.**

### A5. Read the map again (4 min)

```powershell
python $T\envmap.py .
```

Answer in your pair:

| Question | Your answer |
|---|---|
| How many merges + cherry-picks did this take? | |
| How many SHAs exist for F1? For H1? | |
| Is H1 in every environment? | |
| Is the code in Test (where Tosca runs) the same as in Prod? | |
| Support asks "which commit runs in Acceptance?". What do you tell them? | |
| The WIP refactor goes to Test next week. Will the H1 bug come back? | |

> **Fell behind?** `python $T\sandbox.py create --model current ..\tm-lab\current2` then
> `python $T\sandbox.py play --model current ..\tm-lab\current2` plays Part A for you
> (choosing "abort" at the conflict).

---

## Part B: own repo + trunk + flags + promoted artifacts (40 min)

```powershell
cd ..                                              # back to tm-lab
python $T\sandbox.py create --model trunk .\trunk
cd trunk
dir                                                # bash: ls
python $T\envmap.py .
python $T\promote.py status .
```

What's different:
- **TM's own repo.** No other teams' folders, no AEP pipeline file. The app is at the root:
  `tm/`, `tests/`, `deploy/settings/`. TM decides the branch policies and the pipeline.
- one long-lived branch, `main`. Environments are **tags** (`env/dev` … `env/prod`), moved
  only by the pipeline (`promote.py`). Nobody commits to an environment.
- the cosmetic category is **already merged** to main, behind the flag
  `FEATURE_CQ_COSMETIC_CATEGORY`, which is `true` in dev/test and `false` in acc/prod
  (`deploy/settings/*.json`). Deployed is not released.

### B1. F1 on a short-lived branch, straight into main (8 min)

```powershell
git switch -c jdoe/plant-code-validation main
# same code change as A1, now in tm/parsable_ingress.py, plus a test of your own in tests/
uv run --no-project --with pytest pytest -q tests
git commit -am "CP: validate Parsable plant code"
git switch main ; git merge --no-ff jdoe/plant-code-validation -m "Merge PR: plant code validation"
git branch -d jdoe/plant-code-validation
```

### B2. Promote the same commit through the stages (5 min)

```powershell
python $T\promote.py dev  .
python $T\promote.py test .
python $T\promote.py status .
```

Try to skip a stage: `python $T\promote.py prod .` promotes what is on **acc**, not your new
commit. That's the rule: nothing reaches Prod without going through each environment.

### B3. The release: no release branch (5 min)

The PO's brief is the same: timeout + F1 in, cosmetic out. The cosmetic code goes to Prod
**switched off**.

```powershell
python $T\promote.py acc  .
python $T\promote.py prod .
python $T\promote.py status .      # look at the Flags column
```

*Variation (if time):* the functional leads want to try the cosmetic category in Acceptance.
Set `FEATURE_CQ_COSMETIC_CATEGORY` to `"true"` in `deploy/settings/acc.json`, commit to main
and promote. In real life this setting lives in app settings / App Configuration and changes
without a code deploy (Day 2).

### B4. Hotfix H1 on trunk (10 min)

```powershell
git switch -c mvisser/missing-label-batch main
# same failing test + fix as A4, in tests/test_tm.py and tm/sap_sync.py
git commit -am "Hotfix: label batch generator drops the last label"
git switch main ; git merge --no-ff mvisser/missing-label-batch -m "Merge PR: H1"
python $T\promote.py dev . ; python $T\promote.py test . ; python $T\promote.py acc . ; python $T\promote.py prod .
```

No back-merges: every environment receives the fix by being promoted forward.

### B5. Read the map again (5 min)

```powershell
python $T\envmap.py .
git switch --detach env/acc        # "inspect the code running in Acceptance", exactly
git switch main
```

> **Fell behind?** `python $T\sandbox.py play --model trunk .` plays Part B on a fresh trunk
> sandbox.

---

## Part C: compare (10 min, whole room)

| | Env branches (A) | Trunk + flags (B) |
|---|---|---|
| Merges + cherry-picks | | |
| SHAs per change | | |
| Conflicts | | |
| Hotfix in every env? | | |
| Test == Prod code when promoting? | | |
| "What runs in Acceptance?" answer | | |
| How you looked at "the code per environment" | `git switch taskmanagement/acceptance` | `git switch --detach env/acc` |
| Other teams' commits in your history | yes (`quality-analytics`) | none: own repo |

### Questions the room will ask

- **"What if main has unfinished work, not behind a flag, when prod breaks?"** Branch
  `hotfix/…` from `env/prod`, build and promote *that* artifact, then merge the fix into main.
  The fix flows **one way**, and the branch dies after the release. A short-lived release
  branch cut from a tag is fine. A permanent branch per environment is the problem.
- **"Flags everywhere sounds messy."** A flag is temporary. Each one gets an owner and a
  removal ticket at creation, and is deleted after the feature is enabled in Prod.
- **"Business acceptance still needs time."** Yes. It becomes an *approval on the Acceptance
  environment* (Day 2), not a branch. The artifact waits; nobody merges anything.
- **"Who sets the repo rules?"** Trunk needs a branch policy on `main` (PR + green build) and
  permission for the pipeline to move `env/*` tags. In TM's own repo these are settings of
  that repo, not rules inside AEP's monorepo. AEP administers the Azure DevOps organization
  and creates the repo; whether TM then gets admin rights on it, or AEP sets these two for
  TM, is open `[TO CONFIRM: TM admin rights on its repo]`. Put it on the AEP-asks sheet
  either way.

## What you just learned

1. Environment branches turn every promotion into a copy, and copies drift. A hotfix that
   doesn't reach every branch comes back.
2. Promoting one immutable commit (later: one artifact) through environments keeps
   "what runs where" answerable with one command.
3. Feature flags replace selective promotion: deploy everything, release by configuration.

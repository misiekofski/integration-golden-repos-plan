# Lab 4: Release ≠ deploy (60 min, in pairs)

**Goal:** ship a feature to Prod **switched off**, turn it on for one plant, then turn it off
again in seconds, without a deploy, a branch or a rollback. Then produce the release notes
the CP/CQ Confluence pages need.

**Why:** today a release is a merge between environment branches, so "this feature is not in
the release" means keeping commits *out of a branch*. With flags, all code goes to Prod and the
release decision becomes a setting. The release calendar becomes a **feature-enablement
calendar**.

Continue in the Lab 3 sandbox (`..\tm-lab\day2`), with everything deployed (`status` shows
one build everywhere). Same `$T1`, `$T2` as in Lab 3.

## Part A: what a flag does today (10 min)

The sandbox already has one flag: `CQ_COSMETIC_CATEGORY` (the "cosmetic" defect category).

```powershell
python $T2\pipeline_local.py call . dev  quality.map_defect_category cosmetic   # 'COS'
python $T2\pipeline_local.py call . prod quality.map_defect_category cosmetic   # KeyError
Get-Content taskmanagement\deploy\settings\prod.json
```

Same bytes in Dev and Prod (check `status`), different behaviour. The code shipped **dark**.

## Part B: a flag per plant (25 min, code)

The CQ lead wants "cosmetic" in **NL01 only** first, then PL03, then everywhere. An on/off
flag can't do that. Change the flag to accept a list of plants:

| Setting value | Meaning |
|---|---|
| `false` (or missing) | off everywhere |
| `true` | on everywhere |
| `NL01,PL03` | on for those plants only |

1. In `taskmanagement/tm/flags.py`: `is_enabled(name, plant=None)`.
2. In `taskmanagement/tm/quality.py`: `map_defect_category(name, plant=None)` passes the plant on.
3. Tests first, in `taskmanagement/tests/test_flags.py`. Write them without pytest fixtures
   (the local pipeline runs plain `test_*` functions):

```python
import os

from tm.flags import is_enabled


def _with(value: str, plant: str | None) -> bool:
    os.environ["FEATURE_DEMO"] = value
    try:
        return is_enabled("DEMO", plant)
    finally:
        del os.environ["FEATURE_DEMO"]


def test_plant_list_enables_only_listed_plants() -> None:
    assert _with("NL01,PL03", "NL01")
    assert not _with("NL01,PL03", "MX04")


def test_plant_list_without_a_plant_is_off() -> None:
    assert not _with("NL01", None)  # safe default: unknown plant = off


def test_true_means_everywhere() -> None:
    assert _with("true", "MX04")
```

4. Commit to `main` (in real life: PR + review), then run the pipeline through to Prod:

```powershell
git add -A taskmanagement\tm taskmanagement\tests ; git commit -qm "CQ: per-plant feature flags"
python $T2\pipeline_local.py run . --approve acc,prod
```

Stuck? A working `flags.py` is at the end of this file.

## Part C: release it plant by plant (15 min)

```powershell
python $T2\pipeline_local.py call . prod quality.map_defect_category cosmetic NL01   # KeyError: dark
python $T2\pipeline_local.py set  . prod FEATURE_CQ_COSMETIC_CATEGORY=NL01
python $T2\pipeline_local.py call . prod quality.map_defect_category cosmetic NL01   # 'COS'
python $T2\pipeline_local.py call . prod quality.map_defect_category cosmetic PL03   # KeyError
python $T2\pipeline_local.py status .                                                # same digest
```

**NL01 reports a problem.** Two ways back, try both and compare:

```powershell
python $T2\pipeline_local.py set . prod FEATURE_CQ_COSMETIC_CATEGORY=false   # seconds, only this feature
python $T2\pipeline_local.py rollback . prod                                 # whole build, everything in it
python $T2\pipeline_local.py status .
```

Discuss: which one would you use at 02:00? Which one also undoes other teams' fixes?

> In Azure the `set` is an app setting change, which restarts the app. Later the flags move to
> **Azure App Configuration** (a new service: RFC) and change without a restart. Settings in
> `deploy/settings/<env>.json` are the *default per environment*. A manual change in the portal
> drifts from it, so put it back in the repo afterwards.

## Part D: release notes without a release branch (10 min)

```powershell
python $T2\pipeline_local.py notes . prod
```

It lists the merged PRs between the previous and the current Prod deployment that touched
`taskmanagement/`, plus the flag state. In the real pipeline the same comes from the PR titles
and linked work items, and goes to the CP/CQ Confluence page after the Prod stage.

Discuss:
1. The notes say *deployed*. Who announces *enabled*, and where? (Feature-enablement calendar.)
2. When does `CQ_COSMETIC_CATEGORY` get deleted from the code? Who creates that ticket, and when?
3. Which of their current "release" meetings stays, and what does it decide now?

---

### Reference: `flags.py` with plant lists

```python
"""Feature flags read from app settings (FEATURE_<NAME>=true|false|<plant>,<plant>)."""

import os

_TRUE = {"1", "true", "yes", "on"}
_FALSE = {"", "0", "false", "no", "off"}


def is_enabled(name: str, plant: str | None = None) -> bool:
    """True if FEATURE_<name> is on everywhere, or lists ``plant``."""
    raw = os.environ.get(f"FEATURE_{name}", "false").strip()
    if raw.lower() in _TRUE:
        return True
    if raw.lower() in _FALSE or plant is None:
        return False
    return plant.upper() in {p.strip().upper() for p in raw.split(",")}
```

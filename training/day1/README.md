# Day 1: See the system (flow, Conway, and the branch model)

**Goal of the day:** the team describes its own delivery system with numbers, feels why
environment branches hurt, and writes ADR-001 (branching and promotion) themselves.
PO and functional leads attend until lunch.

| Time | Session | Material |
|---|---|---|
| 09:00–09:30 | Opening: their asks mapped to 3 days | deck, section 1 |
| 09:30–10:30 | **Lab 0**: value stream map of one real change | [`lab0-vsm.md`](lab0-vsm.md), `tools/vsm.py` |
| 10:30–10:45 | Break | |
| 10:45–11:30 | Conway's Law and Team Topologies, applied to TM / AEP | deck, section 3 |
| 11:30–12:30 | Why environment branches fail. Trunk, flags, DORA | deck, section 4 |
| 12:30–13:30 | Lunch | |
| 13:30–15:00 | **Lab 1**: feel it, then fix it (env branches vs trunk) | [`lab1-branching.md`](lab1-branching.md) |
| 15:00–15:15 | Break | |
| 15:15–16:15 | **Lab 2**: what actually happens on deploy | [`lab2-artifact.md`](lab2-artifact.md) |
| 16:15–17:00 | Decision round 1: ADR-001 + list of AEP asks | [`adr-001-branching-and-promotion.md`](adr-001-branching-and-promotion.md) |

## Setup (participants, 10 minutes, ideally the week before)

```powershell
git --version          # 2.40 or newer
python --version       # 3.12.x   (or: uv --version)
git clone <this repo> ; cd integration-golden-repos-plan
python training/day1/tools/sandbox.py --help
```

All tools are standard-library Python. Run them with `python …` or `uv run --no-project
python …`. Sandboxes go **outside** this repo (`../tm-lab/...`) so they don't nest Git repos.

## Tools

| Tool | What it does | Used in |
|---|---|---|
| `tools/vsm.py` | Lead time, flow efficiency, hand-offs, rework from a CSV of steps | Lab 0 |
| `tools/sandbox.py` | Creates a stand-in repo: `current` = today's AEP monorepo with env branches; `trunk` = TM's own repo with trunk, flags and `env/*` tags. `play` auto-runs a lab part for catch-up or demo. | Lab 1 |
| `tools/envmap.py` | "Which change is in which environment?" Finds cherry-picked copies. | Lab 1 |
| `tools/promote.py` | Simulated build-once pipeline: moves `env/*` tags in order and logs deployments. `status` = what's deployed where. | Lab 1, 2 |
| `tools/build_artifact.py` | Builds the whole-repo zip vs a TM-only zip with `version.json` (works on both repo shapes). Reproducible digest. | Lab 2 |

## Trainer checklist

- [ ] `uv run pytest training/day1/tests -q` passes on the delivery laptop.
- [ ] Pre-work received: one real change timeline (for Lab 0), the TM pipeline YAML, branch
      policies, plan SKUs (for Lab 2 discussion).
- [ ] Their VSM numbers typed into `vsm-heineken.csv` (copy of `vsm-example.csv`) during the
      session. **The example numbers are illustrative. Never present them as Heineken's.**
- [ ] For each pair, a fresh `../tm-lab/` folder. A spare `play`ed sandbox on the trainer
      machine, for people who fall behind.
- [ ] Optional Azure demo for Lab 2: one Function App (Premium or Dedicated, for slots) in a
      sandbox resource group, `az login` done. See `lab2-artifact.md` § Trainer demo.
- [ ] Printed or shared: ADR-001 template, AEP-asks sheet.

## What participants leave with

1. Their VSM with baseline lead time, flow efficiency, hand-offs, rework (→ DORA baseline).
2. Hands-on evidence, from `envmap.py`, of what env branches do to "what runs where".
3. A TM-only, versioned, reproducible artifact and the `_meta/version` idea.
4. ADR-001 draft, written by them, plus the list of what to ask AEP.

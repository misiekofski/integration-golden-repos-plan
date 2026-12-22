"""Value stream map calculator for one real change (Lab 0).

Fill a CSV with one row per step a change goes through, from "ticket ready" to "running in
Prod". Columns:

    step,owner,work_hours,wait_hours,handoff,rework

* ``work_hours``: time someone actively worked on it.
* ``wait_hours``: time it sat in a queue (waiting for review, a test slot, an approval, a
  release date). Calendar hours, not working hours: a weekend counts.
* ``handoff``: 1 if the step changes who owns the change, else 0.
* ``rework``: 1 if this step sent the change back, or was a merge/cherry-pick that only
  exists because of the branch model, else 0.

Usage::

    python vsm.py ../day1/vsm-example.csv
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path


def analyse(rows: list[dict[str, str]]) -> dict[str, float]:
    """Return lead time, flow efficiency, hand-offs and rework counts."""
    work = sum(float(r["work_hours"]) for r in rows)
    wait = sum(float(r["wait_hours"]) for r in rows)
    lead = work + wait
    return {
        "steps": len(rows),
        "work_hours": work,
        "wait_hours": wait,
        "lead_time_days": lead / 24,
        "flow_efficiency_pct": 100 * work / lead if lead else 0.0,
        "handoffs": sum(int(r["handoff"]) for r in rows),
        "rework_steps": sum(int(r["rework"]) for r in rows),
    }


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("csv", type=Path)
    path: Path = parser.parse_args().csv
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    print(f"\n{'Step':<44}{'Owner':<18}{'Work h':>8}{'Wait h':>8}  Notes")
    print("-" * 96)
    for r in rows:
        notes = ", ".join(
            n for n, k in (("hand-off", "handoff"), ("rework", "rework")) if r[k] == "1"
        )
        print(
            f"{r['step'][:43]:<44}{r['owner'][:17]:<18}{float(r['work_hours']):>8.1f}"
            f"{float(r['wait_hours']):>8.1f}  {notes}"
        )
    s = analyse(rows)
    longest = max(rows, key=lambda r: float(r["wait_hours"]))
    print("-" * 96)
    print(
        f"Lead time:        {s['lead_time_days']:.1f} days ({s['work_hours']:.0f} h work, "
        f"{s['wait_hours']:.0f} h waiting)"
    )
    print(f"Flow efficiency:  {s['flow_efficiency_pct']:.1f}%  (work / lead time)")
    print(f"Hand-offs:        {s['handoffs']}")
    print(f"Rework steps:     {s['rework_steps']}")
    print(f"Longest wait:     {longest['step']} ({float(longest['wait_hours']):.0f} h)\n")


if __name__ == "__main__":
    main()

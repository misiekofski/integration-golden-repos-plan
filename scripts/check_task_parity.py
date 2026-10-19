"""Assert that ``Makefile`` and ``make.ps1`` offer the same targets.

The team is on Windows 11 and ``make`` is not installed there, so the repo ships
both. Two task runners stay in step for about a month on good intentions; after
that someone adds a target to the Makefile, CI stays green because CI runs on
Linux, and the Windows users -- the people the second file exists for -- are the
ones who discover it.

So: a gate. It is six lines of real logic and it removes the whole failure mode.

Usage::

    uv run python scripts/check_task_parity.py
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
MAKEFILE = REPO_ROOT / "Makefile"
PS1 = REPO_ROOT / "make.ps1"

# `.PHONY: name` is the declaration every Makefile target here carries.
MAKE_TARGET = re.compile(r"^\.PHONY:\s*([a-zA-Z0-9_-]+)\s*$", re.MULTILINE)
# A `switch` arm: `'name' {` or `'a' { ... }`, single-quoted at the start of a line.
PS1_TARGET = re.compile(r"^\s{4}'([a-zA-Z0-9_-]+)'\s*\{", re.MULTILINE)

# Targets that exist in one runner on purpose.
EXPECTED_ONLY_IN_MAKE: set[str] = set()
EXPECTED_ONLY_IN_PS1: set[str] = {"default"}


def main() -> int:
    """Compare the two task runners. Returns a process exit code."""
    if not MAKEFILE.exists() or not PS1.exists():
        print("Both Makefile and make.ps1 must exist.", file=sys.stderr)  # noqa: T201
        return 1

    make_targets = set(MAKE_TARGET.findall(MAKEFILE.read_text(encoding="utf-8")))
    ps1_targets = set(PS1_TARGET.findall(PS1.read_text(encoding="utf-8")))

    missing_from_ps1 = make_targets - ps1_targets - EXPECTED_ONLY_IN_MAKE
    missing_from_make = ps1_targets - make_targets - EXPECTED_ONLY_IN_PS1

    if not missing_from_ps1 and not missing_from_make:
        print(f"Task runners agree on {len(make_targets)} targets.")  # noqa: T201
        return 0

    print("Makefile and make.ps1 have drifted:\n", file=sys.stderr)  # noqa: T201
    for target in sorted(missing_from_ps1):
        print(f"  - '{target}' is in the Makefile but not in make.ps1", file=sys.stderr)  # noqa: T201
    for target in sorted(missing_from_make):
        print(f"  - '{target}' is in make.ps1 but not in the Makefile", file=sys.stderr)  # noqa: T201
    print(  # noqa: T201
        "\nAdd the missing target, or list it in EXPECTED_ONLY_IN_* in this script "
        "with a comment saying why it is one-sided.",
        file=sys.stderr,
    )
    return 1


if __name__ == "__main__":
    raise SystemExit(main())

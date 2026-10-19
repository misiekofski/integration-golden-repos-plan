"""CI gate 6a: the deprecation register must agree with the contract.

Governance implemented as a build gate instead of a policy document. See
:mod:`orders_api.deprecation` for the rules this enforces.

Usage::

    uv run python scripts/check_deprecations.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from orders_api.deprecation import DeprecationRegister, check_deprecations  # noqa: E402

SPEC = REPO_ROOT / "contracts" / "openapi.yaml"
REGISTER = REPO_ROOT / "contracts" / "deprecations.yaml"


def main() -> int:
    """Check the register against the spec. Returns a process exit code."""
    if not SPEC.exists():
        print(f"{SPEC} does not exist. Run scripts/export_openapi.py.", file=sys.stderr)  # noqa: T201
        return 1

    spec = yaml.safe_load(SPEC.read_text(encoding="utf-8"))
    raw = yaml.safe_load(REGISTER.read_text(encoding="utf-8")) if REGISTER.exists() else {}
    register = DeprecationRegister.model_validate(raw or {})

    problems = check_deprecations(spec, register)
    if problems:
        print("Deprecation register and contract disagree:\n", file=sys.stderr)  # noqa: T201
        for problem in problems:
            print(f"  - {problem}", file=sys.stderr)  # noqa: T201
        print(  # noqa: T201
            "\nFix contracts/deprecations.yaml, or un-deprecate the operation.",
            file=sys.stderr,
        )
        return 1

    count = len(register.deprecations)
    print(f"Deprecation register is consistent ({count} deprecated operation(s)).")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

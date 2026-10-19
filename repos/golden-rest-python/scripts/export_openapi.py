"""Write ``contracts/openapi.yaml`` from the running application.

CI gate 4 ("spec freshness") runs this and then ``git diff --exit-code``. If the
code and the committed contract disagree, the build fails and the reviewer is shown
the diff. That is the mechanism that stops the contract rotting -- a generated
artifact nobody diffs is a generated artifact nobody trusts.

Usage::

    uv run python scripts/export_openapi.py            # write the file
    uv run python scripts/export_openapi.py --check    # exit 1 if it would change
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import yaml

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from orders_api.config import Settings  # noqa: E402
from orders_api.main import create_app  # noqa: E402

OUTPUT = REPO_ROOT / "contracts" / "openapi.yaml"

BANNER = """\
# Generated from the code by scripts/export_openapi.py. Do not edit by hand.
#
# This file is the reviewed artifact. A pull request that changes behaviour without
# changing this file is wrong; a pull request that changes this file shows the
# reviewer exactly what consumers will see. CI regenerates it and fails on a diff.
"""


def build_spec() -> str:
    """Render the OpenAPI document as YAML.

    Built with fixed, non-environment settings so the output is reproducible: the
    document must not change because someone's shell had a different
    ``PUBLIC_BASE_URL``, or the freshness gate becomes a coin toss.
    """
    settings = Settings(
        env="local",  # type: ignore[arg-type]
        auth_enabled=False,
        service_version="0.1.0",
        public_base_url="https://api.example.com",
        auth_issuer="https://login.microsoftonline.com/00000000-0000-0000-0000-000000000000/v2.0",
        auth_audience="api://orders",
        auth_jwks_url="https://login.microsoftonline.com/common/discovery/v2.0/keys",
    )
    app = create_app(settings)
    return yaml.safe_dump(app.openapi(), sort_keys=False, allow_unicode=True, width=100)


def main() -> int:
    """Write or check the contract. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check",
        action="store_true",
        help="Do not write; exit 1 if the committed file is stale.",
    )
    args = parser.parse_args()

    rendered = BANNER + build_spec()

    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != rendered:
            print(  # noqa: T201 -- this is a CLI
                "contracts/openapi.yaml is stale. Run:\n"
                "  uv run python scripts/export_openapi.py\n"
                "and commit the result.",
                file=sys.stderr,
            )
            return 1
        print("contracts/openapi.yaml is up to date.")  # noqa: T201
        return 0

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(rendered, encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(REPO_ROOT)}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Emit ``scripts/schema.sql`` from the SQLAlchemy metadata.

The same argument as ``export_openapi.py``: a checked-in artifact that is
*generated* and *diffed* stays true, and one that is hand-maintained does not.
CI runs this with ``--check``.

This is not a migration tool. Alembic owns migrations from the first change after
go-live; this file is the bootstrap for local dev and for the testcontainers
fixture, and the CI job ``schema-matches-migrations`` asserts the two agree.

Usage::

    uv run python scripts/generate_schema.py            # write
    uv run python scripts/generate_schema.py --check    # exit 1 if stale
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateIndex, CreateTable

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

from orders_api.repositories.tables import Base  # noqa: E402

OUTPUT = REPO_ROOT / "scripts" / "schema.sql"

BANNER = """\
-- Generated from the SQLAlchemy metadata by scripts/generate_schema.py.
-- Do not edit by hand; run the script and commit the result.
--
-- This is the bootstrap schema: docker compose applies it on first start, and the
-- integration tests apply it to a throwaway Postgres container. Alembic owns
-- migrations from the first change after go-live.
"""


def render() -> str:
    """Render the full DDL for the Postgres dialect."""
    dialect = postgresql.dialect()
    statements: list[str] = []
    for table in Base.metadata.sorted_tables:
        statements.append(str(CreateTable(table).compile(dialect=dialect)).strip() + ";")
        statements.extend(
            str(CreateIndex(index).compile(dialect=dialect)).strip() + ";"
            for index in sorted(table.indexes, key=lambda i: i.name or "")
        )
    return BANNER + "\n" + "\n\n".join(statements) + "\n"


def main() -> int:
    """Write or check the schema. Returns a process exit code."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Exit 1 if the file is stale.")
    args = parser.parse_args()

    rendered = render()
    if args.check:
        current = OUTPUT.read_text(encoding="utf-8") if OUTPUT.exists() else ""
        if current != rendered:
            print(  # noqa: T201
                "scripts/schema.sql is stale. Run:\n"
                "  uv run python scripts/generate_schema.py\n"
                "and commit the result.",
                file=sys.stderr,
            )
            return 1
        print("scripts/schema.sql is up to date.")  # noqa: T201
        return 0

    OUTPUT.write_text(rendered, encoding="utf-8")
    print(f"Wrote {OUTPUT.relative_to(REPO_ROOT)}")  # noqa: T201
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

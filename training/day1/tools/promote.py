"""Simulated "build once, promote many" pipeline for the trunk sandbox.

A real pipeline builds one artifact from ``main`` and deploys that same artifact to each
environment in order. This tool does the bookkeeping part locally:

* ``dev`` takes the tip of ``main``; ``test`` takes whatever is on ``env/dev``;
  ``acc`` takes ``env/test``; ``prod`` takes ``env/acc``. You cannot skip a stage.
* Each promotion force-moves the ``env/<name>`` tag and appends to a deployment log, so
  "what is deployed where" is one command away, and ``git checkout env/acc`` gives you the
  exact code running in Acceptance, the same comfort as an env branch with no merges.
* Feature-flag settings come from ``taskmanagement/deploy/settings/<env>.json``.

Usage::

    python promote.py dev  ../sandbox-trunk
    python promote.py test ../sandbox-trunk
    python promote.py status ../sandbox-trunk
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import itertools

from _common import ENV_ORDER, git, ref_exists, short, subject

SOURCE = {"dev": "main", "test": "env/dev", "acc": "env/test", "prod": "env/acc"}


def _log_path(repo: Path) -> Path:
    return repo / ".git" / "tm-deployments.jsonl"


def flags_for(repo: Path, sha: str, env: str) -> dict[str, str]:
    """Return the env's settings file as of ``sha`` (empty if absent)."""
    raw = git(repo, "show", f"{sha}:taskmanagement/deploy/settings/{env}.json", check=False)
    try:
        return dict(json.loads(raw)) if raw else {}
    except json.JSONDecodeError:
        return {}


def promote(repo: Path, env: str) -> str:
    """Move env/<env> to the SHA currently on the previous stage. Return the SHA."""
    source = SOURCE[env]
    if not ref_exists(repo, source):
        sys.exit(f"cannot promote to {env}: {source} does not exist yet")
    sha = git(repo, "rev-parse", f"{source}^{{commit}}")
    target = f"env/{env}"
    previous = git(repo, "rev-parse", f"{target}^{{commit}}") if ref_exists(repo, target) else None
    if previous == sha:
        print(f"{env:<5} already at {short(sha)}  {subject(repo, sha)}")
        return sha

    tm_changed = previous is None or bool(
        git(repo, "diff", "--name-only", previous, sha, "--", "taskmanagement/")
    )
    git(repo, "tag", "-f", target, sha)
    entry = {
        "env": env,
        "sha": sha,
        "from": source,
        "subject": subject(repo, sha),
        "at": datetime.now(UTC).isoformat(timespec="seconds"),
        "flags": flags_for(repo, sha, env),
        "tm_changed": tm_changed,
    }
    with _log_path(repo).open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")

    note = (
        ""
        if tm_changed
        else "  (no change under taskmanagement/: a path-filtered pipeline would skip this)"
    )
    print(f"{env:<5} <- {short(sha)} from {source:<9} {entry['subject']}{note}")
    return sha


def status(repo: Path) -> None:
    """Print what is deployed where, and what the next promotion would carry."""
    print(f"\n{'Env':<6}{'SHA':<10}{'Deployed commit':<60}Flags")
    print("-" * 100)
    for env in ENV_ORDER:
        tag = f"env/{env}"
        if not ref_exists(repo, tag):
            print(f"{env:<6}{'-':<10}(never deployed)")
            continue
        sha = git(repo, "rev-parse", f"{tag}^{{commit}}")
        flags = ", ".join(f"{k}={v}" for k, v in flags_for(repo, sha, env).items()) or "-"
        print(f"{env:<6}{short(sha):<10}{subject(repo, sha)[:58]:<60}{flags}")

    print("\nWaiting for the next promotion (git log env/<next>..env/<this>):")
    for env, nxt in itertools.pairwise(ENV_ORDER):
        if ref_exists(repo, f"env/{env}") and ref_exists(repo, f"env/{nxt}"):
            pending = git(repo, "log", "--oneline", "--no-merges", f"env/{nxt}..env/{env}")
            lines = pending.splitlines() if pending else []
            print(f"  {env} -> {nxt}: {len(lines)} commit(s)")
            for line in lines:
                print(f"      {line}")
    print()


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("target", choices=[*ENV_ORDER, "status"])
    parser.add_argument("repo", type=Path)
    args = parser.parse_args()
    repo = args.repo.resolve()
    if args.target == "status":
        status(repo)
    else:
        promote(repo, args.target)


if __name__ == "__main__":
    main()

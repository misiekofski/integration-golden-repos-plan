"""Small helpers shared by the Day 1 lab tools. Standard library only."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ENV_BRANCHES = {
    "dev": "taskmanagement/development",
    "test": "taskmanagement/test",
    "acc": "taskmanagement/acceptance",
    "prod": "main",
}
ENV_TAGS = {env: f"env/{env}" for env in ("dev", "test", "acc", "prod")}
ENV_ORDER = ("dev", "test", "acc", "prod")

# Where the Task Management app lives. In the as-is AEP monorepo it is one folder among other
# teams' folders. In TM's own repo (the target) it is the repo root.
MONOREPO_APP_DIR = "taskmanagement/"


class GitError(RuntimeError):
    """A git command failed."""


def git(repo: Path, *args: str, check: bool = True, env: dict[str, str] | None = None) -> str:
    """Run git in ``repo`` and return stdout (stripped)."""
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env={**os.environ, **env} if env else None,
    )
    if check and proc.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed:\n{proc.stdout}\n{proc.stderr}")
    return proc.stdout.strip()


def ref_exists(repo: Path, ref: str) -> bool:
    """True if ``ref`` resolves to a commit."""
    return bool(git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False))


def env_refs(repo: Path) -> dict[str, str]:
    """Return env -> ref, preferring env/* tags (trunk model) over env branches."""
    if all(ref_exists(repo, f"refs/tags/{tag}") for tag in ENV_TAGS.values()):
        return {env: f"refs/tags/{tag}" for env, tag in ENV_TAGS.items()}
    if all(ref_exists(repo, branch) for branch in ENV_BRANCHES.values()):
        return dict(ENV_BRANCHES)
    sys.exit(
        f"{repo} has neither env/* tags nor the taskmanagement/* env branches. "
        "Did you run sandbox.py create?"
    )


def app_root(repo: Path, ref: str = "HEAD") -> str:
    """Return the app's path prefix at ``ref``: ``taskmanagement/`` in the monorepo, else ``""``."""
    listed = git(repo, "ls-tree", "--name-only", ref, MONOREPO_APP_DIR.rstrip("/"), check=False)
    return MONOREPO_APP_DIR if listed else ""


def short(sha: str) -> str:
    """Return a 7-character SHA."""
    return sha[:7]


def subject(repo: Path, ref: str) -> str:
    """Return the commit subject line of ``ref``."""
    return git(repo, "log", "-1", "--format=%s", ref)

"""Which change is in which environment?

Works on both sandbox models (and on any repo with the same ref names):

* env branches ``taskmanagement/{development,test,acceptance}`` + ``main``, or
* moving tags ``env/{dev,test,acc,prod}``.

A cherry-picked copy has a different SHA from its original. envmap links copies to their
original through the ``(cherry picked from commit …)`` trailer and through ``git patch-id``,
then shows for each change whether an environment has the exact commit (``X``), only a copy
(``c``) or nothing (``.``).

Usage::

    python envmap.py ../sandbox-current
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import ENV_ORDER, app_root, env_refs, git, short

PICKED = re.compile(r"\(cherry picked from commit ([0-9a-f]{40})\)")


class _Groups:
    """Union-find over commit SHAs."""

    def __init__(self) -> None:
        self.parent: dict[str, str] = {}

    def find(self, sha: str) -> str:
        self.parent.setdefault(sha, sha)
        while self.parent[sha] != sha:
            self.parent[sha] = self.parent[self.parent[sha]]
            sha = self.parent[sha]
        return sha

    def union(self, a: str, b: str) -> None:
        self.parent[self.find(a)] = self.find(b)


def _patch_ids(repo: Path, refs: list[str]) -> dict[str, str]:
    log = subprocess.run(
        ["git", "-C", str(repo), "log", "--no-merges", "-p", "--format=commit %H", *refs],
        capture_output=True,
        check=True,
    ).stdout
    out = subprocess.run(
        ["git", "-C", str(repo), "patch-id", "--stable"],
        input=log,
        capture_output=True,
        check=True,
    ).stdout.decode()
    ids: dict[str, str] = {}
    for line in out.splitlines():
        patch_id, sha = line.split()
        ids[sha] = patch_id
    return ids


def build_map(repo: Path) -> tuple[dict[str, str], list[dict[str, object]]]:
    """Return (env -> ref, rows). Each row: subject, original, copies, cells per env."""
    refs = env_refs(repo)
    ref_list = [refs[e] for e in ENV_ORDER]
    root = git(repo, "rev-list", "--max-parents=0", ref_list[-1]).splitlines()
    raw = git(
        repo,
        "log",
        "--no-merges",
        "--reverse",
        "--topo-order",
        "--format=%H%x1f%s%x1f%b%x1e",
        *ref_list,
    )
    commits: list[tuple[str, str]] = []
    is_copy: set[str] = set()
    groups = _Groups()
    for record in filter(None, (r.strip() for r in raw.split("\x1e"))):
        sha, subj, body = ([*record.split("\x1f"), "", ""])[:3]
        if sha in root:
            continue
        commits.append((sha, subj))
        groups.find(sha)
        for original in PICKED.findall(body):
            groups.union(sha, original)
            is_copy.add(sha)

    by_patch: dict[str, str] = {}
    for sha, patch_id in _patch_ids(repo, ref_list).items():
        if sha in groups.parent:
            if patch_id in by_patch:
                groups.union(sha, by_patch[patch_id])
            else:
                by_patch[patch_id] = sha

    reachable = {env: set(git(repo, "rev-list", refs[env]).splitlines()) for env in ENV_ORDER}
    rows: list[dict[str, object]] = []
    seen: dict[str, dict[str, object]] = {}
    for sha, subj in commits:
        key = groups.find(sha)
        if key not in seen:
            seen[key] = {"subject": subj, "original": sha, "members": [sha]}
            rows.append(seen[key])
        else:
            seen[key]["members"].append(sha)  # type: ignore[attr-defined]
    for row in rows:
        members: list[str] = row["members"]  # type: ignore[assignment]
        original = next((m for m in members if m not in is_copy), members[0])
        row["original"] = original
        cells = {}
        for env in ENV_ORDER:
            if original in reachable[env]:
                cells[env] = "X"
            elif any(m in reachable[env] for m in members):
                cells[env] = "c"
            else:
                cells[env] = "."
        row["cells"] = cells
    return refs, rows


def env_summary(repo: Path, refs: dict[str, str]) -> list[tuple[str, str, str, str]]:
    """Per env: ref, tip SHA, and whether its Task Management code equals prod's."""
    app = app_root(repo, refs["prod"]) or "."
    out = []
    for env in ENV_ORDER:
        ref = refs[env]
        tip = short(git(repo, "rev-parse", ref))
        if env == "prod":
            same = "(this is prod)"
        else:
            changed = git(repo, "diff", "--name-only", refs["prod"], ref, "--", app)
            files = [f for f in changed.splitlines() if f]
            same = "yes" if not files else f"NO: {len(files)} file(s) differ"
        out.append((env, ref.removeprefix("refs/tags/"), tip, same))
    return out


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("repo", type=Path)
    repo = parser.parse_args().repo.resolve()
    refs, rows = build_map(repo)

    print(f"\n{'Change':<58}" + "".join(f"{e:>6}" for e in ENV_ORDER) + "  SHAs")
    print("-" * 90)
    copies_total = 0
    for row in rows:
        cells: dict[str, str] = row["cells"]  # type: ignore[assignment]
        members: list[str] = row["members"]  # type: ignore[assignment]
        copies_total += len(members) - 1
        subj = str(row["subject"])
        subj = subj if len(subj) <= 56 else subj[:53] + "..."
        print(f"{subj:<58}" + "".join(f"{cells[e]:>6}" for e in ENV_ORDER) + f"  {len(members)}")
    print("\nLegend: X = this exact commit   c = only a cherry-picked copy   . = missing")
    print(f"Cherry-picked copies in history: {copies_total}")

    print(f"\n{'Env':<6}{'Ref':<30}{'Tip':<10}TM code identical to prod?")
    print("-" * 90)
    for env, ref, tip, same in env_summary(repo, refs):
        print(f"{env:<6}{ref:<30}{tip:<10}{same}")
    print(
        "\nQuestions: Is the hotfix everywhere? Did Tosca (Test) test the code that is in prod?"
        "\n           Which SHA would you give support for 'what runs in Acceptance'?\n"
    )


if __name__ == "__main__":
    main()

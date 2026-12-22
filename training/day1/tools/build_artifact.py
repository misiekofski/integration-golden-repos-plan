"""Build the deployment package two ways and compare them (Lab 2).

* ``whole-repo``: what the current pipeline does. Zip every tracked file in the repo.
* ``tm-only``: zip only the Task Management app (no tests, deploy settings, pipelines, infra or
  docs), with the Function App at the package root and a ``version.json`` that says exactly
  what was built. In the as-is AEP monorepo the app is ``taskmanagement/``; in TM's own repo
  it is the repo root.

The zip is reproducible: the same commit always gives the same SHA-256. That digest is the
artifact identity that "build once, promote many" carries from Dev to Prod.

Usage::

    python build_artifact.py ../sandbox-current                 # HEAD of the checked-out branch
    python build_artifact.py ../sandbox-trunk --ref env/acc     # what Acceptance runs
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import app_root, git, short

APP_EXCLUDE = ("tests/", "deploy/", "pipelines/", "infra/", "docs/")
FIXED_TIME = (1980, 1, 1, 0, 0, 0)


def _blob(repo: Path, ref: str, path: str) -> bytes:
    return subprocess.run(
        ["git", "-C", str(repo), "show", f"{ref}:{path}"], capture_output=True, check=True
    ).stdout


def _write_zip(target: Path, entries: dict[str, bytes]) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in sorted(entries):
            info = zipfile.ZipInfo(name, date_time=FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, entries[name])


def version_info(repo: Path, ref: str, build_id: str) -> dict[str, str]:
    """What goes into version.json (and, in a real pipeline, into app settings)."""
    sha = git(repo, "rev-parse", f"{ref}^{{commit}}")
    return {
        "git_sha": sha,
        "git_ref": ref,
        "commit_subject": git(repo, "log", "-1", "--format=%s", sha),
        "committed_at": git(repo, "log", "-1", "--format=%cI", sha),
        "build_id": build_id,
    }


def build(repo: Path, ref: str, mode: str, out: Path, build_id: str = "local") -> dict[str, object]:
    """Build one package; return its stats."""
    paths = git(repo, "ls-tree", "-r", "--name-only", ref).splitlines()
    prefix = app_root(repo, ref)
    if mode == "whole-repo":
        entries = {p: _blob(repo, ref, p) for p in paths}
    else:
        entries = {
            p.removeprefix(prefix): _blob(repo, ref, p)
            for p in paths
            if p.startswith(prefix) and not p.removeprefix(prefix).startswith(APP_EXCLUDE)
        }
        entries["version.json"] = (
            json.dumps(version_info(repo, ref, build_id), indent=2) + "\n"
        ).encode()

    target = out / f"{mode}-{short(git(repo, 'rev-parse', ref))}.zip"
    _write_zip(target, entries)
    names = list(entries)
    return {
        "mode": mode,
        "path": target,
        "files": len(names),
        "bytes": target.stat().st_size,
        "sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "other_teams": sum(1 for n in names if mode == "whole-repo" and not n.startswith(prefix)),
        "tests_shipped": sum(1 for n in names if "tests/" in n),
        "function_app_at_root": "function_app.py" in names,
        "version_json": "version.json" in names,
    }


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("repo", type=Path)
    parser.add_argument("--ref", default="HEAD")
    parser.add_argument("--out", type=Path, default=None, help="default: <repo>/../artifacts")
    parser.add_argument("--build-id", default="local")
    args = parser.parse_args()
    repo = args.repo.resolve()
    out = (args.out or repo.parent / "artifacts").resolve()

    results = [
        build(repo, args.ref, mode, out, args.build_id) for mode in ("whole-repo", "tm-only")
    ]
    rows = [
        ("files in package", "files"),
        ("size (bytes)", "bytes"),
        ("other teams' files", "other_teams"),
        ("test files shipped", "tests_shipped"),
        ("function_app.py at package root", "function_app_at_root"),
        ("version.json inside", "version_json"),
    ]
    print(
        f"\nPackages built from {args.ref} ({short(git(repo, 'rev-parse', args.ref))}) into {out}\n"
    )
    print(f"{'':<34}{'whole-repo':>16}{'tm-only':>16}")
    print("-" * 66)
    for label, key in rows:
        print(f"{label:<34}{results[0][key]!s:>16}{results[1][key]!s:>16}")
    ratio = int(results[0]["bytes"]) / max(int(results[1]["bytes"]), 1)  # type: ignore[call-overload]
    print(f"\nwhole-repo is {ratio:.1f}x larger.")
    if not app_root(repo, args.ref):
        print("Own repo: no other teams' files. The artifact still leaves out tests and settings.")
    print(f"tm-only sha256: {results[1]['sha256']}")
    print("Run the build again: the digest does not change. Promote THAT digest, never rebuild.\n")


if __name__ == "__main__":
    main()

"""A local "build once, promote many" pipeline for the trunk sandbox (Labs 3 and 4).

It runs the same stages as ``pipelines/azure-pipelines.yml``, on a laptop, against the Day 1
trunk sandbox (TM's own repo). No Azure needed. Each environment is a folder that plays the
role of a Function App: the deployed package, its app settings, and what was deployed when.

Stages::

    Validate  compile + unit tests of the TM app on main
    Build     ONE tm-only zip with version.json, reproducible digest
    Dev       deploy + smoke test
    Test      deploy + smoke test + Tosca gate (stub)
    Acc       approval (Quality Lead) + deploy + smoke test
    Prod      approval (PO / functional lead) + deploy + smoke test, auto-rollback on failure

Usage::

    python pipeline_local.py run     REPO [--approve acc,prod] [--tosca fail] [--smoke-fail ENV]
    python pipeline_local.py approve REPO acc|prod          # continue a run waiting for approval
    python pipeline_local.py status  REPO                   # what runs where, which bytes
    python pipeline_local.py set     REPO ENV KEY=VALUE     # change an app setting, no deploy
    python pipeline_local.py call    REPO ENV MODULE.FUNC [ARGS...]   # run code as deployed
    python pipeline_local.py rollback REPO ENV              # redeploy the previous build
    python pipeline_local.py notes   REPO ENV               # release notes of the last deploy
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path

DAY1_TOOLS = Path(__file__).resolve().parents[2] / "day1" / "tools"
sys.path.insert(0, str(DAY1_TOOLS))

import build_artifact  # noqa: E402  (Day 1 tool, reused on purpose: same artifact)
from _common import ENV_ORDER, app_root, git, ref_exists, short, subject  # noqa: E402

# Same rule as the YAML trigger's `paths: exclude`: a change that only touches these does
# not start a run.
DOCS_ONLY = ("docs/", "README.md")
APPROVERS = {"acc": "Quality Lead", "prod": "PO / functional lead"}
SMOKE_PAYLOAD = {"taskId": "SMOKE-1", "plantCode": "NL01", "status": "done"}


class StageFailed(RuntimeError):
    """A stage failed; the run stops there."""


# ----------------------------------------------------------------------------- state on disk


def _state(repo: Path) -> Path:
    path = repo / ".git" / "tm-pipeline"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _env_dir(repo: Path, env: str) -> Path:
    return _state(repo) / "envs" / env


def _read_json(path: Path, default: object) -> object:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def _read_dict(path: Path) -> dict[str, object]:
    data = _read_json(path, {})
    return data if isinstance(data, dict) else {}


def _write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


def _append(path: Path, entry: dict[str, object]) -> None:
    with path.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry) + "\n")


def _lines(path: Path) -> list[dict[str, object]]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def builds(repo: Path) -> list[dict[str, object]]:
    """All builds, oldest first."""
    return _lines(_state(repo) / "builds.jsonl")


def deployments(repo: Path, env: str | None = None) -> list[dict[str, object]]:
    """Deployments made by this tool, oldest first (optionally for one env)."""
    rows = [r for r in _lines(repo / ".git" / "tm-deployments.jsonl") if "build_id" in r]
    return [r for r in rows if env is None or r["env"] == env]


def deployed(repo: Path, env: str) -> dict[str, object] | None:
    """What the env runs now, or None."""
    data = _read_json(_env_dir(repo, env) / "deployed.json", None)
    return data if isinstance(data, dict) else None


# ----------------------------------------------------------------------------- stages


def validate(repo: Path, sha: str) -> str:
    """Compile and unit-test the TM app as committed at ``sha``. Return a summary."""
    prefix = app_root(repo, sha)
    with tempfile.TemporaryDirectory() as tmp:
        raw = subprocess.run(
            ["git", "-C", str(repo), "archive", "--format=zip", sha, *([prefix] if prefix else [])],
            capture_output=True,
            check=True,
        ).stdout
        zipfile.ZipFile(io.BytesIO(raw)).extractall(tmp)
        root = Path(tmp) / prefix
        proc = subprocess.run(
            [sys.executable, "-m", "compileall", "-q", str(root)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise StageFailed(f"compile failed:\n{proc.stdout}{proc.stderr}")
        proc = subprocess.run(
            [sys.executable, str(Path(__file__)), "_unittests", str(root)],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.returncode != 0:
            raise StageFailed(f"unit tests failed:\n{proc.stdout}{proc.stderr}")
        return proc.stdout.strip().splitlines()[-1]


def _run_unittests(root: Path) -> int:
    """Run test_* functions without pytest (stdlib only). Tests that need fixtures are skipped."""
    import importlib.util
    import inspect
    import traceback

    sys.path.insert(0, str(root))
    passed = failed = skipped = 0
    for file in sorted((root / "tests").glob("test_*.py")):
        spec = importlib.util.spec_from_file_location(file.stem, file)
        if spec is None or spec.loader is None:
            continue
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for name, fn in inspect.getmembers(module, inspect.isfunction):
            if not name.startswith("test_") or fn.__module__ != module.__name__:
                continue
            if inspect.signature(fn).parameters:
                skipped += 1
                print(f"SKIP {file.name}::{name} (uses pytest fixtures)")
                continue
            try:
                fn()
                passed += 1
            except Exception:  # report every failing test, keep going
                failed += 1
                print(f"FAIL {file.name}::{name}\n{traceback.format_exc()}")
    print(f"{passed} passed, {failed} failed, {skipped} skipped")
    return 1 if failed or not passed else 0


def build(repo: Path, sha: str) -> dict[str, object]:
    """Build the tm-only artifact once. Reuse it if this commit was already built."""
    for existing in reversed(builds(repo)):
        if existing["sha"] == sha and Path(str(existing["zip"])).exists():
            return existing
    n = len(builds(repo)) + 1
    build_id = f"{datetime.now(UTC):%Y.%m.%d}.{n}"
    out = _state(repo) / "artifacts" / build_id
    result = build_artifact.build(repo, sha, "tm-only", out, build_id=build_id)
    entry = {
        "build_id": build_id,
        "sha": sha,
        "subject": subject(repo, sha),
        "zip": str(result["path"]),
        "digest": result["sha256"],
        "at": _now(),
    }
    _append(_state(repo) / "builds.jsonl", entry)
    return entry


def settings_for(repo: Path, sha: str, env: str) -> dict[str, str]:
    """App settings: deploy/settings/<env>.json at the build's commit, then manual overrides."""
    raw = git(repo, "show", f"{sha}:{app_root(repo, sha)}deploy/settings/{env}.json", check=False)
    base = dict(json.loads(raw)) if raw else {}
    overrides = _read_dict(_env_dir(repo, env) / "overrides.json")
    return {**base, **overrides, "TM_ENVIRONMENT": env}


def call(repo: Path, env: str, target: str, args: list[str]) -> tuple[bool, str]:
    """Run ``tm.<module>.<function>(*args)`` from the env's deployed package and settings."""
    app = _env_dir(repo, env) / "app"
    if not app.exists():
        return False, f"{env} has nothing deployed"
    settings = _read_dict(_env_dir(repo, env) / "settings.json")
    module, _, func = target.rpartition(".")
    code = (
        "import importlib, json, sys\n"
        f"sys.path.insert(0, {str(app)!r})\n"
        f"fn = getattr(importlib.import_module('tm.{module}'), {func!r})\n"
        "try:\n"
        "    print(repr(fn(*json.loads(sys.argv[1]))))\n"
        "except Exception as exc:\n"
        "    print(f'{type(exc).__name__}: {exc}'); sys.exit(1)\n"
    )
    env_vars = {k: v for k, v in os.environ.items() if not k.startswith("FEATURE_")}
    proc = subprocess.run(
        [sys.executable, "-c", code, json.dumps(args)],
        capture_output=True,
        text=True,
        env={**env_vars, **{k: str(v) for k, v in settings.items()}},
        check=False,
    )
    return proc.returncode == 0, (proc.stdout + proc.stderr).strip()


def smoke_test(repo: Path, env: str, expected: dict[str, object], force_fail: bool) -> None:
    """What the pipeline checks after every deploy: right version, and the code starts."""
    stamp = json.loads((_env_dir(repo, env) / "app" / "version.json").read_text(encoding="utf-8"))
    if stamp["git_sha"] != expected["sha"]:
        raise StageFailed(
            f"/_meta/version says {short(stamp['git_sha'])}, expected {expected['sha']}"
        )
    ok, out = call(repo, env, "parsable_ingress.parse_task_event", [SMOKE_PAYLOAD])
    if not ok:
        raise StageFailed(f"smoke call failed: {out}")
    if force_fail:
        raise StageFailed("smoke test failed (simulated with --smoke-fail)")


def deploy(repo: Path, env: str, entry: dict[str, object], note: str = "") -> None:
    """Unpack the artifact into the env, apply settings, move env/<env>, log it."""
    target = _env_dir(repo, env)
    app = target / "app"
    if app.exists():
        shutil.rmtree(app)
    zip_path = Path(str(entry["zip"]))
    with zipfile.ZipFile(zip_path) as zf:
        zf.extractall(app)
    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    if digest != entry["digest"]:
        raise StageFailed(f"artifact {entry['build_id']} changed on disk: refusing to deploy")
    sha = str(entry["sha"])
    settings = settings_for(repo, sha, env)
    _write_json(target / "settings.json", settings)
    _write_json(
        target / "deployed.json",
        {"build_id": entry["build_id"], "sha": sha, "digest": digest, "at": _now()},
    )
    git(repo, "tag", "-f", f"env/{env}", sha)
    _append(
        repo / ".git" / "tm-deployments.jsonl",
        {
            "env": env,
            "sha": sha,
            "from": f"build {entry['build_id']}",
            "build_id": entry["build_id"],
            "digest": digest,
            "subject": entry["subject"],
            "at": _now(),
            "flags": {k: v for k, v in settings.items() if k.startswith("FEATURE_")},
            "note": note,
        },
    )


def rollback(repo: Path, env: str, reason: str) -> dict[str, object] | None:
    """Redeploy the build that ran in ``env`` before the current one. No rebuild."""
    current = deployed(repo, env)
    history = [
        d for d in deployments(repo, env) if current and d["build_id"] != current["build_id"]
    ]
    if not history:
        print(f"  {env}: nothing to roll back to")
        return None
    previous_id = history[-1]["build_id"]
    entry = next(b for b in builds(repo) if b["build_id"] == previous_id)
    deploy(repo, env, entry, note=f"rollback: {reason}")
    print(
        f"  {env}: rolled back to build {previous_id} ({short(str(entry['sha']))}), same bytes as before"
    )
    return entry


# ----------------------------------------------------------------------------- the run


def _deploy_stage(repo: Path, env: str, entry: dict[str, object], opts: dict[str, object]) -> None:
    deploy(repo, env, entry)
    try:
        smoke_test(repo, env, entry, force_fail=opts.get("smoke_fail") == env)
    except StageFailed as exc:
        print(f"  {env}: deployed build {entry['build_id']}, SMOKE TEST FAILED: {exc}")
        if env == "prod":
            rollback(repo, env, str(exc))
        raise
    print(
        f"  {env}: deployed build {entry['build_id']} ({short(str(entry['digest']))}), smoke test OK"
    )
    if env == "test":
        if opts.get("tosca") == "fail":
            raise StageFailed("Tosca regression FAILED in Test. Acc and Prod stay untouched.")
        print("  test: Tosca regression passed (stub)")


def _continue(repo: Path, run: dict[str, object], approvals: set[str]) -> None:
    entry = next(b for b in builds(repo) if b["build_id"] == run["build_id"])
    remaining = list(run["remaining"])  # type: ignore[call-overload]
    run_file = _state(repo) / "run.json"
    try:
        while remaining:
            env = remaining[0]
            if env in APPROVERS and env not in approvals:
                run["remaining"] = remaining
                _write_json(run_file, run)
                print(
                    f"  {env}: WAITING for approval by {APPROVERS[env]}.  "
                    f"Continue with:  python pipeline_local.py approve <repo> {env}"
                )
                return
            if env in APPROVERS:
                print(f"  {env}: approved by {APPROVERS[env]}")
            _deploy_stage(repo, env, entry, run)
            remaining.pop(0)
    except StageFailed as exc:
        run_file.unlink(missing_ok=True)
        print(f"\nRun {entry['build_id']} STOPPED: {exc}")
        raise SystemExit(1) from exc
    run_file.unlink(missing_ok=True)
    print(f"\nRun {entry['build_id']} done: one build, deployed to {', '.join(ENV_ORDER)}.")


def run(repo: Path, approvals: set[str], tosca: str, smoke_fail: str | None, force: bool) -> None:
    """Validate main, build once, promote through the environments."""
    sha = git(repo, "rev-parse", "main^{commit}")
    print(f"Pipeline run for main @ {short(sha)}  {subject(repo, sha)}\n")

    last = builds(repo)[-1] if builds(repo) else None
    if last and not force and last["sha"] != sha:
        changed = git(repo, "diff", "--name-only", str(last["sha"]), sha).splitlines()
        if changed and all(f.startswith(DOCS_ONLY) for f in changed):
            print("  trigger: only docs changed since the last build (paths: exclude). Skipped.")
            print("  (use --force to run anyway)")
            return

    try:
        print(f"  validate: {validate(repo, sha)}")
    except StageFailed as exc:
        print(f"  validate: FAILED\n{exc}\nNothing was built or deployed.")
        raise SystemExit(1) from exc
    known = {b["build_id"] for b in builds(repo)}
    entry = build(repo, sha)
    how = "reused: this commit was already built" if entry["build_id"] in known else "built once"
    print(f"  build: {entry['build_id']}  sha256 {short(str(entry['digest']))}...  ({how})")
    run_state = {
        "build_id": entry["build_id"],
        "remaining": list(ENV_ORDER),
        "tosca": tosca,
        "smoke_fail": smoke_fail,
    }
    _continue(repo, run_state, approvals)


def approve(repo: Path, env: str) -> None:
    """Approve the waiting stage and continue the run."""
    run_state = _read_json(_state(repo) / "run.json", None)
    if not isinstance(run_state, dict) or run_state["remaining"][0] != env:
        sys.exit(f"no run is waiting for approval of {env}")
    print(f"Continuing run {run_state['build_id']}\n")
    _continue(repo, run_state, {env})


# ----------------------------------------------------------------------------- reports


def status(repo: Path) -> None:
    """What runs where: build, commit, artifact digest, feature flags."""
    print(f"\n{'Env':<6}{'Build':<14}{'SHA':<9}{'Artifact sha256':<18}{'Flags'}")
    print("-" * 90)
    digests = set()
    for env in ENV_ORDER:
        d = deployed(repo, env)
        if not d:
            print(f"{env:<6}(nothing deployed)")
            continue
        digests.add(d["digest"])
        settings = _read_dict(_env_dir(repo, env) / "settings.json")
        flags = (
            ", ".join(f"{k}={v}" for k, v in settings.items() if k.startswith("FEATURE_")) or "-"
        )
        print(
            f"{env:<6}{d['build_id']!s:<14}{short(str(d['sha'])):<9}{str(d['digest'])[:12] + '...':<18}{flags}"
        )
    if len(digests) == 1:
        print("\nAll environments run the SAME bytes. Only settings differ.")
    run_state = _read_json(_state(repo) / "run.json", None)
    if isinstance(run_state, dict):
        print(
            f"\nRun {run_state['build_id']} is waiting for approval of {run_state['remaining'][0]}."
        )
    print()


def release_notes(repo: Path, env: str) -> str:
    """Markdown notes for the last deployment of ``env``: PRs merged since the previous one."""
    history = deployments(repo, env)
    if not history:
        return f"Nothing has been deployed to {env}."
    current = history[-1]
    older = [d for d in history if d["sha"] != current["sha"]]
    base = str(older[-1]["sha"]) if older else None
    span = f"{base}..{current['sha']}" if base else str(current["sha"])
    prefix = app_root(repo, str(current["sha"]))
    skip = [f":(exclude){prefix}{p}" for p in DOCS_ONLY]  # same rule as the trigger
    log = git(repo, "log", "--first-parent", "--format=%h %s", span, "--", prefix or ".", *skip)
    lines = [
        f"## Task Management release, build {current['build_id']} -> {env}",
        "",
        f"Commit `{short(str(current['sha']))}` | artifact sha256 `{str(current['digest'])[:12]}` | "
        f"deployed {current['at']}",
        "",
    ]
    lines += [f"- {line}" for line in log.splitlines()] or ["- (no changes to the app)"]
    settings = _read_dict(_env_dir(repo, env) / "settings.json")
    flags = {k: v for k, v in settings.items() if k.startswith("FEATURE_")}
    if flags:
        lines += ["", "Feature flags in this environment now:"]
        lines += [f"- `{k}` = `{v}`" for k, v in flags.items()]
    return "\n".join(lines)


# ----------------------------------------------------------------------------- CLI


def main() -> None:
    """CLI entry point."""
    if len(sys.argv) == 3 and sys.argv[1] == "_unittests":
        raise SystemExit(_run_unittests(Path(sys.argv[2])))

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("run")
    p.add_argument("repo", type=Path)
    p.add_argument("--approve", default="", help="comma-separated: acc,prod")
    p.add_argument("--tosca", choices=["pass", "fail"], default="pass")
    p.add_argument("--smoke-fail", choices=ENV_ORDER, default=None)
    p.add_argument("--force", action="store_true", help="run even if only docs changed")
    for name in ("approve", "rollback", "notes"):
        p = sub.add_parser(name)
        p.add_argument("repo", type=Path)
        p.add_argument("env", choices=ENV_ORDER)
    p = sub.add_parser("status")
    p.add_argument("repo", type=Path)
    p = sub.add_parser("set")
    p.add_argument("repo", type=Path)
    p.add_argument("env", choices=ENV_ORDER)
    p.add_argument("assignment", help="KEY=VALUE")
    p = sub.add_parser("call")
    p.add_argument("repo", type=Path)
    p.add_argument("env", choices=ENV_ORDER)
    p.add_argument("target", help="module.function inside tm/, e.g. quality.map_defect_category")
    p.add_argument("args", nargs="*")
    a = parser.parse_args()

    repo = a.repo.resolve()
    if not ref_exists(repo, "main"):
        sys.exit(f"{repo} is not a sandbox (no main). Create one with day1/tools/sandbox.py.")

    if a.cmd == "run":
        approvals = {x.strip() for x in a.approve.split(",") if x.strip()}
        run(repo, approvals, a.tosca, a.smoke_fail, a.force)
    elif a.cmd == "approve":
        approve(repo, a.env)
    elif a.cmd == "status":
        status(repo)
    elif a.cmd == "rollback":
        if not rollback(repo, a.env, "manual"):
            raise SystemExit(1)
    elif a.cmd == "notes":
        print(release_notes(repo, a.env))
    elif a.cmd == "set":
        key, _, value = a.assignment.partition("=")
        overrides_file = _env_dir(repo, a.env) / "overrides.json"
        overrides = _read_dict(overrides_file)
        overrides[key] = value
        _write_json(overrides_file, overrides)
        d = deployed(repo, a.env)
        if d:
            _write_json(
                _env_dir(repo, a.env) / "settings.json", settings_for(repo, str(d["sha"]), a.env)
            )
        print(
            f"{a.env}: {key}={value}  (app setting changed, nothing redeployed, digest unchanged)"
        )
    elif a.cmd == "call":
        ok, out = call(repo, a.env, a.target, a.args)
        print(out)
        raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()

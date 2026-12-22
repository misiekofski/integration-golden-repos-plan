"""Create (and optionally auto-play) the Day 1 branching sandbox.

A small, neutral stand-in for the Task Management (TM) code: a Function App split into three
domains (Parsable ingress, Quality, SAP sync). Two models:

* ``current`` (as-is): an AEP-owned monorepo where Task Management is the folder
  ``taskmanagement/`` next to other teams' folders, with the long-lived environment branches
  used today (``taskmanagement/development`` → ``test`` → ``acceptance`` → ``release`` →
  ``main``), seeded with the kind of drift such a model accumulates.
* ``trunk`` (target): TM's own repository, app at the repo root. One ``main``, short-lived
  branches, feature flags, and moving ``env/*`` tags that record what is deployed where.

Usage::

    python sandbox.py create  --model current  ../sandbox-current
    python sandbox.py play    --model current  ../sandbox-current   # trainer/catch-up
    python sandbox.py create  --model trunk    ../sandbox-trunk
    python sandbox.py play    --model trunk    ../sandbox-trunk
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _common import GitError, git

# ----------------------------------------------------------------------------- file contents

PARSABLE_V0 = '''"""Parsable applet/webhook payloads (Connected Production)."""

from dataclasses import dataclass


@dataclass(frozen=True)
class TaskEvent:
    task_id: str
    plant_code: str
    status: str


def parse_task_event(payload: dict[str, object]) -> TaskEvent:
    """Turn a Parsable applet/webhook JSON body into a TaskEvent."""
    status = str(payload["status"])
    task_id = str(payload["taskId"])
    # Plant code arrives as a dynamic tag in the applet JSON.
    # BAs have not specified the format yet.
    plant_code = str(payload.get("plantCode", ""))
    return TaskEvent(task_id=task_id, plant_code=plant_code, status=status)
'''

# Old hotfix already in prod: Parsable sends "Done", "DONE" and "done".
PARSABLE_STATUS_FIX = PARSABLE_V0.replace(
    'status = str(payload["status"])', 'status = str(payload["status"]).lower()'
)

QUALITY_V0 = '''"""Defect category mapping (Connected Quality)."""

DEFECT_CATEGORIES = {
    "label": "LBL",
    "packaging": "PKG",
    "fill-level": "FIL",
}


def map_defect_category(name: str) -> str:
    """Map a Parsable defect category to the SAP QM code."""
    return DEFECT_CATEGORIES[name.lower()]
'''

QUALITY_COSMETIC = QUALITY_V0.replace(
    '    "fill-level": "FIL",\n', '    "fill-level": "FIL",\n    "cosmetic": "COS",\n'
)

QUALITY_COSMETIC_FLAGGED = '''"""Defect category mapping (Connected Quality)."""

from tm.flags import is_enabled

DEFECT_CATEGORIES = {
    "label": "LBL",
    "packaging": "PKG",
    "fill-level": "FIL",
}


def map_defect_category(name: str) -> str:
    """Map a Parsable defect category to the SAP QM code."""
    categories = dict(DEFECT_CATEGORIES)
    if is_enabled("CQ_COSMETIC_CATEGORY"):
        categories["cosmetic"] = "COS"
    return categories[name.lower()]
'''

SAP_V0 = '''"""SAP sync via Solace (label batches, timeouts)."""

# Timeout for calls that go through Solace to SAP.
SAP_TIMEOUT_SECONDS = 10


# ------------------------------------------------------------------------------------
# Label batches
# ------------------------------------------------------------------------------------


def generate_label_batch(labels: list[str], batch_size: int = 50) -> list[list[str]]:
    """Split labels into the batches SAP accepts."""
    return [labels[i : i + batch_size] for i in range(0, len(labels) - 1, batch_size)]
'''

SAP_TIMEOUT_30 = SAP_V0.replace("SAP_TIMEOUT_SECONDS = 10", "SAP_TIMEOUT_SECONDS = 30")

# WIP refactor on development only. It touches the same lines as hotfix H1.
SAP_WIP_REFACTOR_FROM = (
    "    return [labels[i : i + batch_size] for i in range(0, len(labels) - 1, batch_size)]\n"
)
SAP_WIP_REFACTOR_TO = (
    "    batches: list[list[str]] = []\n"
    "    for start in range(0, len(labels) - 1, batch_size):  # TODO: make async\n"
    "        batches.append(labels[start : start + batch_size])\n"
    "    return batches\n"
)

# Hotfix H1: the last label (or a single label) is dropped.
H1_FROM = "range(0, len(labels) - 1, batch_size)"
H1_TO = "range(0, len(labels), batch_size)"

F1_APPEND = '''

PLANT_CODE_PATTERN = re.compile(r"^[A-Z]{2}\\d{2}$")


def validated_plant_code(raw: object) -> str:
    """Return the plant code, or raise ValueError if it is not like 'NL01'."""
    code = str(raw or "")
    if not PLANT_CODE_PATTERN.match(code):
        raise ValueError(f"invalid plant code: {code!r}")
    return code
'''

FLAGS = '''"""Feature flags read from app settings (FEATURE_<NAME>=true|false).

Deploy is not release: code ships dark and a setting turns it on per environment.
"""

import os


def is_enabled(name: str) -> bool:
    """Return True if FEATURE_<name> is set to a true-ish value."""
    return os.environ.get(f"FEATURE_{name}", "false").strip().lower() in {"1", "true", "yes", "on"}
'''

FUNCTION_APP = '''"""Task Management Function App (lab sandbox: three of the ~70 functions)."""

import json
from pathlib import Path

import azure.functions as func

from tm.parsable_ingress import parse_task_event
from tm.quality import map_defect_category
from tm.sap_sync import generate_label_batch

app = func.FunctionApp(http_auth_level=func.AuthLevel.FUNCTION)


@app.route(route="parsable/task-events", methods=["POST"])
def parsable_task_event(req: func.HttpRequest) -> func.HttpResponse:
    event = parse_task_event(req.get_json())
    return func.HttpResponse(json.dumps({"accepted": event.task_id}), status_code=202)


@app.route(route="quality/defects/{category}", methods=["GET"])
def defect_code(req: func.HttpRequest) -> func.HttpResponse:
    code = map_defect_category(req.route_params["category"])
    return func.HttpResponse(json.dumps({"code": code}))


@app.route(route="sap/label-batches", methods=["POST"])
def label_batches(req: func.HttpRequest) -> func.HttpResponse:
    batches = generate_label_batch(req.get_json()["labels"])
    return func.HttpResponse(json.dumps({"batches": len(batches)}))


@app.route(route="_meta/version", methods=["GET"])
def version(req: func.HttpRequest) -> func.HttpResponse:
    """What code is this? Answers from version.json written by the pipeline."""
    stamp = Path(__file__).with_name("version.json")
    body = stamp.read_text() if stamp.exists() else json.dumps({"git_sha": "unknown: no version stamp"})
    return func.HttpResponse(body, mimetype="application/json")
'''

TESTS = """from tm.parsable_ingress import parse_task_event
from tm.quality import map_defect_category


def test_parse_task_event() -> None:
    event = parse_task_event({"taskId": 7, "plantCode": "NL01", "status": "done"})
    assert event.task_id == "7"
    assert event.plant_code == "NL01"


def test_known_defect_category() -> None:
    assert map_defect_category("Label") == "LBL"
"""

CONFTEST = """import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
"""

ROOT_README = """# heineken-aep-monorepo (lab sandbox)

A neutral stand-in for the AEP monorepo. Task Management lives in `taskmanagement/`;
the other folders belong to other teams and are not ours to change.
"""

AEP_PIPELINE = """# AEP pipeline (as-is sketch): syntax check, zip the WHOLE repo, deploy.
trigger:
  branches:
    include: [main, taskmanagement/*]
steps:
  - script: python -m compileall -q .
    displayName: Syntax check
  - task: ArchiveFiles@2
    inputs:
      rootFolderOrFile: $(Build.SourcesDirectory)
      archiveFile: $(Build.ArtifactStagingDirectory)/app.zip
  - task: AzureFunctionApp@2
    inputs:
      package: $(Build.ArtifactStagingDirectory)/app.zip
"""


def _inspection_csv() -> str:
    rng = random.Random(7)  # noqa: S311 - deterministic sample data, not crypto
    plants = ["NL01", "NL02", "PL03", "MX04", "VN05"]
    rows = ["inspection_id,plant,line,payload"]
    rows += [
        f"INS-{i:06d},{rng.choice(plants)},{rng.randint(1, 12)},{rng.getrandbits(160):040x}"
        for i in range(16000)
    ]
    return "\n".join(rows) + "\n"


TM_REPO_README = """# task-management (lab sandbox)

A neutral stand-in for TM's own repository: the Task Management Function App
(Connected Production / Connected Quality), moved out of the AEP monorepo. TM owns this
repo, its branch policies and its pipeline. AEP owns the Azure subscriptions.
"""


def tm_app_files(prefix: str) -> dict[str, str]:
    """The Task Management app, placed under ``prefix`` ("taskmanagement/" or "")."""
    files = {
        "host.json": json.dumps({"version": "2.0", "functionTimeout": "00:05:00"}, indent=2) + "\n",
        "requirements.txt": "azure-functions\n",
        "function_app.py": FUNCTION_APP,
        "tm/__init__.py": "",
        "tm/parsable_ingress.py": PARSABLE_V0,
        "tm/quality.py": QUALITY_V0,
        "tm/sap_sync.py": SAP_V0,
        "tests/conftest.py": CONFTEST,
        "tests/test_tm.py": TESTS,
    }
    return {f"{prefix}{rel}": content for rel, content in files.items()}


def monorepo_files() -> dict[str, str]:
    """As-is: all files of the AEP monorepo's initial commit."""
    return {
        "README.md": ROOT_README,
        "aep-platform/README.md": "# AEP platform team\n\nShared pipelines and helpers.\n",
        "aep-platform/pipelines/azure-pipelines.yml": AEP_PIPELINE,
        "aep-platform/shared/logging_helpers.py": '"""Shared logging (AEP)."""\n\n'
        "import logging\n\nLOG = logging.getLogger('aep')\n",
        "connected-planning/README.md": "# Connected Planning (other team)\n",
        "connected-planning/planner/function_app.py": '"""Another team\'s Function App."""\n',
        "quality-analytics/README.md": "# Quality Analytics (other team)\n",
        "quality-analytics/notebooks/oee_report.py": '"""OEE report notebook export."""\n'
        "\nTARGET_OEE = 0.85\n",
        "quality-analytics/data/sample_inspections.csv": _inspection_csv(),
        "taskmanagement/README.md": "# Task Management (CP/CQ)\n\nOur folder.\n",
        **tm_app_files("taskmanagement/"),
    }


def tm_repo_files() -> dict[str, str]:
    """Target: all files of TM's own repo. App at the root, flags, settings per environment."""
    files = {"README.md": TM_REPO_README, **tm_app_files(""), "tm/flags.py": FLAGS}
    for env, on in {"dev": True, "test": True, "acc": False, "prod": False}.items():
        files[f"deploy/settings/{env}.json"] = (
            json.dumps({"FEATURE_CQ_COSMETIC_CATEGORY": str(on).lower()}, indent=2) + "\n"
        )
    return files


# ----------------------------------------------------------------------------- repo driver


class Sandbox:
    """Drives a sandbox repo with deterministic authors and dates."""

    def __init__(self, path: Path) -> None:
        """Bind to ``path``."""
        self.path = path
        self._tick = 0

    def _env(self, author: str) -> dict[str, str]:
        self._tick += 1
        date = f"2027-01-{1 + self._tick // 8:02d}T{9 + self._tick % 8:02d}:00:00+01:00"
        email = f"{author}@example.invalid"
        return {
            "GIT_AUTHOR_NAME": author,
            "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": author,
            "GIT_COMMITTER_EMAIL": email,
            "GIT_AUTHOR_DATE": date,
            "GIT_COMMITTER_DATE": date,
        }

    def run(self, *args: str, author: str = "trainer", check: bool = True) -> str:
        """Run a git command with a deterministic author/date."""
        return git(self.path, *args, env=self._env(author), check=check)

    def write(self, files: dict[str, str]) -> None:
        """Write files (relative paths) into the working tree."""
        for rel, content in files.items():
            target = self.path / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8", newline="\n")

    def edit(self, rel: str, old: str, new: str) -> None:
        """Replace ``old`` with ``new`` in one file; fail loudly if absent."""
        target = self.path / rel
        text = target.read_text(encoding="utf-8")
        if old not in text:
            raise SystemExit(
                f"{rel}: expected text not found; sandbox state is not what the lab expects"
            )
        target.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")

    def commit(self, message: str, author: str = "trainer") -> str:
        """Stage everything and commit; return the SHA."""
        self.run("add", "-A")
        self.run("commit", "-q", "-m", message, author=author)
        return self.run("rev-parse", "HEAD")

    def checkout(self, branch: str, create_from: str | None = None) -> None:
        """Switch branch, optionally creating it."""
        if create_from:
            self.run("switch", "-q", "-C", branch, create_from)
        else:
            self.run("switch", "-q", branch)

    def merge(self, branch: str, message: str, author: str = "trainer") -> None:
        """Merge with a merge commit (what a completed PR does)."""
        self.run("merge", "-q", "--no-ff", branch, "-m", message, author=author)

    def cherry_pick(self, sha: str, author: str = "trainer") -> bool:
        """Cherry-pick with -x. On conflict, abort and return False (what tired people do)."""
        try:
            self.run("cherry-pick", "-x", sha, author=author)
        except GitError:
            self.run("cherry-pick", "--abort", check=False)
            return False
        return True


def init_repo(path: Path, model: str) -> Sandbox:
    """Create the repo with the initial import commit on main."""
    if path.exists() and any(path.iterdir()):
        raise SystemExit(f"{path} exists and is not empty; pick a new folder")
    path.mkdir(parents=True, exist_ok=True)
    sb = Sandbox(path)
    git(path, "init", "-q", "-b", "main")
    git(path, "config", "core.autocrlf", "false")
    git(path, "config", "user.name", "you")
    git(path, "config", "user.email", "you@example.invalid")
    if model == "current":
        sb.write(monorepo_files())
        sb.commit("Import Task Management function app into AEP monorepo", author="aep-admin")
    else:
        sb.write(tm_repo_files())
        sb.commit("Task Management function app in its own repo", author="tm-lead")
    return sb


# ----------------------------------------------------------------------------- current model

TM = "taskmanagement"
DEV, TEST, ACC, REL = (f"{TM}/development", f"{TM}/test", f"{TM}/acceptance", f"{TM}/release")


def create_current(path: Path) -> None:
    """Seed the env-branch model with realistic drift."""
    sb = init_repo(path, "current")
    for branch in (DEV, TEST, ACC, REL):
        sb.run("branch", branch, "main")

    # A change promoted the usual way: dev, then cherry-picked to test and acceptance.
    sb.checkout(DEV)
    sb.edit(f"{TM}/tm/sap_sync.py", "SAP_TIMEOUT_SECONDS = 10", "SAP_TIMEOUT_SECONDS = 30")
    timeout = sb.commit("SAP: raise Solace/SAP timeout to 30s", author="akowalski")
    sb.checkout(TEST)
    sb.cherry_pick(timeout, author="akowalski")
    sb.checkout(ACC)
    sb.cherry_pick(timeout, author="akowalski")

    # An old prod hotfix, applied to main and acceptance, but forgotten on test and development.
    sb.checkout("mvisser/hotfix/parsable-status-casing", create_from="main")
    sb.write({f"{TM}/tm/parsable_ingress.py": PARSABLE_STATUS_FIX})
    old_fix = sb.commit("Fix: accept Parsable status in any casing", author="mvisser")
    sb.checkout("main")
    sb.merge("mvisser/hotfix/parsable-status-casing", "Merge hotfix: Parsable status casing")
    sb.checkout(ACC)
    sb.cherry_pick(old_fix, author="mvisser")

    # A CQ feature: in dev and test, not approved for the next release.
    sb.checkout(DEV)
    sb.write({f"{TM}/tm/quality.py": QUALITY_COSMETIC})
    cosmetic = sb.commit("CQ: add 'cosmetic' defect category", author="pnowak")
    sb.checkout(TEST)
    sb.cherry_pick(cosmetic, author="pnowak")

    # Work in progress on development that touches the label batch generator.
    sb.checkout(DEV)
    sb.edit(f"{TM}/tm/sap_sync.py", SAP_WIP_REFACTOR_FROM, SAP_WIP_REFACTOR_TO)
    sb.commit("SAP: refactor label batch generator (WIP)", author="akowalski")

    # Another team commits to main. With a whole-repo zip, this ships inside our app too.
    sb.checkout("main")
    sb.edit("quality-analytics/notebooks/oee_report.py", "TARGET_OEE = 0.85", "TARGET_OEE = 0.87")
    sb.commit("quality-analytics: raise OEE target", author="qa-team")

    sb.checkout(DEV)
    sb.run("branch", "-q", "-D", "mvisser/hotfix/parsable-status-casing")


def play_current(path: Path) -> None:
    """Auto-play Lab 1 Part A: F1 through all branches, a release, and hotfix H1."""
    sb = Sandbox(path)
    sb._tick = 100
    ops = {"merges": 0, "cherry_picks": 0, "conflicts_skipped": []}

    # F1: plant-code validation, developed on a feature branch off development.
    sb.checkout("jdoe/feature/plant-code-validation", create_from=DEV)
    sb.edit(
        f"{TM}/tm/parsable_ingress.py",
        "from dataclasses import dataclass",
        "import re\nfrom dataclasses import dataclass",
    )
    text = (path / f"{TM}/tm/parsable_ingress.py").read_text(encoding="utf-8") + F1_APPEND
    sb.write({f"{TM}/tm/parsable_ingress.py": text})
    f1 = sb.commit("CP: validate Parsable plant code", author="jdoe")
    sb.checkout(DEV)
    sb.merge("jdoe/feature/plant-code-validation", "Merge PR: plant code validation")
    ops["merges"] += 1

    # Selective promotion: F1 and the timeout go on; the cosmetic category must stay behind.
    for branch in (TEST, ACC):
        sb.checkout(branch)
        if sb.cherry_pick(f1, author="jdoe"):
            ops["cherry_picks"] += 1
        else:
            ops["conflicts_skipped"].append(f"F1 -> {branch}")

    # Release: cut release from the acceptance state, merge it to main.
    sb.checkout(REL, create_from=ACC)
    sb.checkout("main")
    sb.merge(REL, "Release 2027.01: merge taskmanagement/release into main", author="release-mgr")
    ops["merges"] += 1

    # Hotfix H1 from prod, then back-propagated main -> acceptance -> test -> development.
    sb.checkout("mvisser/hotfix/missing-label-batch-generator", create_from="main")
    sb.edit(f"{TM}/tm/sap_sync.py", H1_FROM, H1_TO)
    h1 = sb.commit("Hotfix: label batch generator drops the last label", author="mvisser")
    sb.checkout("main")
    sb.merge("mvisser/hotfix/missing-label-batch-generator", "Merge hotfix: missing label batch")
    ops["merges"] += 1
    for branch in (ACC, TEST, DEV):
        sb.checkout(branch)
        if sb.cherry_pick(h1, author="mvisser"):
            ops["cherry_picks"] += 1
        else:
            ops["conflicts_skipped"].append(f"H1 -> {branch}")

    print("Part A auto-played on the env-branch model:")
    print(f"  merges: {ops['merges']}   cherry-picks: {ops['cherry_picks']}")
    for skipped in ops["conflicts_skipped"]:
        print(f"  CONFLICT, skipped 'for later': {skipped}")
    print("Now run:  python envmap.py", path)


# ----------------------------------------------------------------------------- trunk model


def _deploy_log(path: Path, env: str, sha: str, note: str) -> None:
    log = path / ".git" / "tm-deployments.jsonl"
    with log.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"env": env, "sha": sha, "note": note, "at": "seed"}) + "\n")


def create_trunk(path: Path) -> None:
    """Seed the trunk model in TM's own repo: main, flags, env/* tags."""
    sb = init_repo(path, "trunk")
    base = sb.run("rev-parse", "HEAD")

    sb.checkout("akowalski/sap-timeout", create_from="main")
    sb.edit("tm/sap_sync.py", "SAP_TIMEOUT_SECONDS = 10", "SAP_TIMEOUT_SECONDS = 30")
    sb.commit("SAP: raise Solace/SAP timeout to 30s", author="akowalski")
    sb.checkout("main")
    sb.merge("akowalski/sap-timeout", "Merge PR: SAP timeout 30s")
    timeout = sb.run("rev-parse", "HEAD")

    sb.checkout("pnowak/cq-cosmetic", create_from="main")
    sb.write({"tm/quality.py": QUALITY_COSMETIC_FLAGGED})
    sb.commit("CQ: 'cosmetic' defect category behind CQ_COSMETIC_CATEGORY flag", author="pnowak")
    sb.checkout("main")
    sb.merge("pnowak/cq-cosmetic", "Merge PR: cosmetic category (dark)")
    cosmetic = sb.run("rev-parse", "HEAD")

    for branch in ("akowalski/sap-timeout", "pnowak/cq-cosmetic"):
        sb.run("branch", "-q", "-D", branch)
    for env, sha in {"prod": base, "acc": timeout, "test": cosmetic, "dev": cosmetic}.items():
        sb.run("tag", "-f", f"env/{env}", sha)
        _deploy_log(path, env, sha, "seed")


def play_trunk(path: Path) -> None:
    """Auto-play Lab 1 Part B: F1 and H1 on trunk, promoted with promote.py."""
    import promote  # local tool

    sb = Sandbox(path)
    sb._tick = 100
    sb.checkout("jdoe/plant-code-validation", create_from="main")
    sb.edit(
        "tm/parsable_ingress.py",
        "from dataclasses import dataclass",
        "import re\nfrom dataclasses import dataclass",
    )
    text = (path / "tm/parsable_ingress.py").read_text(encoding="utf-8") + F1_APPEND
    sb.write({"tm/parsable_ingress.py": text})
    sb.commit("CP: validate Parsable plant code", author="jdoe")
    sb.checkout("main")
    sb.merge("jdoe/plant-code-validation", "Merge PR: plant code validation")
    sb.run("branch", "-q", "-D", "jdoe/plant-code-validation")
    for env in ("dev", "test", "acc", "prod"):
        promote.promote(path, env)

    sb.checkout("mvisser/missing-label-batch", create_from="main")
    sb.edit("tm/sap_sync.py", H1_FROM, H1_TO)
    sb.commit("Hotfix: label batch generator drops the last label", author="mvisser")
    sb.checkout("main")
    sb.merge("mvisser/missing-label-batch", "Merge PR: missing label batch (hotfix)")
    sb.run("branch", "-q", "-D", "mvisser/missing-label-batch")
    for env in ("dev", "test", "acc", "prod"):
        promote.promote(path, env)

    print("Part B auto-played on trunk: 2 merges, 0 cherry-picks, 8 promotions.")
    print("Now run:  python envmap.py", path, "  and  python promote.py status", path)


# ----------------------------------------------------------------------------- CLI


def main() -> None:
    """CLI entry point."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("action", choices=["create", "play"])
    parser.add_argument("--model", choices=["current", "trunk"], required=True)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    path: Path = args.path.resolve()
    if args.action == "create":
        (create_current if args.model == "current" else create_trunk)(path)
        print(f"Sandbox ({args.model} model) created at {path}")
    else:
        (play_current if args.model == "current" else play_trunk)(path)


if __name__ == "__main__":
    main()

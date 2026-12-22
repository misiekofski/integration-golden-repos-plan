"""The Day 1 lab tools must tell the story the slides tell. Run before every delivery."""

import importlib
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))

sandbox = importlib.import_module("sandbox")
envmap = importlib.import_module("envmap")
promote = importlib.import_module("promote")
build_artifact = importlib.import_module("build_artifact")
vsm = importlib.import_module("vsm")


def _row(rows, prefix):
    return next(r for r in rows if str(r["subject"]).startswith(prefix))


def test_current_model_drifts_and_loses_the_hotfix_on_development(tmp_path):
    repo = tmp_path / "current"
    sandbox.create_current(repo)
    sandbox.play_current(repo)
    _, rows = envmap.build_map(repo)

    hotfix = _row(rows, "Hotfix: label batch")
    assert hotfix["cells"] == {"dev": ".", "test": "c", "acc": "c", "prod": "X"}
    assert _row(rows, "CQ: add 'cosmetic'")["cells"]["prod"] == "."
    assert sum(len(r["members"]) - 1 for r in rows) >= 6  # cherry-picked copies


def test_trunk_model_has_one_sha_per_change_and_no_copies(tmp_path):
    repo = tmp_path / "trunk"
    sandbox.create_trunk(repo)
    sandbox.play_trunk(repo)
    _, rows = envmap.build_map(repo)

    assert all(len(r["members"]) == 1 for r in rows)
    assert all(set(r["cells"].values()) == {"X"} for r in rows)


def test_promote_cannot_skip_a_stage(tmp_path):
    repo = tmp_path / "trunk"
    sandbox.create_trunk(repo)
    sandbox.git(repo, "tag", "-d", "env/test")
    with pytest.raises(SystemExit):
        promote.promote(repo, "acc")


def test_monorepo_whole_repo_zip_ships_other_teams_and_tm_only_does_not(tmp_path):
    repo = tmp_path / "current"
    sandbox.create_current(repo)
    whole = build_artifact.build(repo, "main", "whole-repo", tmp_path / "a")
    tm = build_artifact.build(repo, "main", "tm-only", tmp_path / "a")

    assert whole["other_teams"] > 0 and tm["other_teams"] == 0
    assert tm["function_app_at_root"] and tm["tests_shipped"] == 0
    assert int(whole["bytes"]) > 20 * int(tm["bytes"])


def test_own_repo_artifact_is_app_only_reproducible_and_versioned(tmp_path):
    repo = tmp_path / "trunk"
    sandbox.create_trunk(repo)
    assert not (repo / "taskmanagement").exists()  # TM's own repo: app at the root
    tm = build_artifact.build(repo, "HEAD", "tm-only", tmp_path / "a")
    again = build_artifact.build(repo, "HEAD", "tm-only", tmp_path / "b")

    assert tm["function_app_at_root"] and tm["version_json"] and tm["tests_shipped"] == 0
    assert tm["other_teams"] == 0
    assert tm["sha256"] == again["sha256"]


def test_vsm_example_numbers():
    import csv

    with (TOOLS.parent / "vsm-example.csv").open(encoding="utf-8") as fh:
        stats = vsm.analyse(list(csv.DictReader(fh)))
    assert stats["flow_efficiency_pct"] < 10
    assert stats["rework_steps"] == 6

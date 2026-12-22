"""The Day 2 local pipeline must behave the way Labs 3 and 4 say it does."""

import importlib
import sys
from pathlib import Path

import pytest
import yaml

DAY2 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DAY2 / "tools"))
sys.path.insert(0, str(DAY2.parent / "day1" / "tools"))

pl = importlib.import_module("pipeline_local")
sandbox = importlib.import_module("sandbox")
git = importlib.import_module("_common").git


@pytest.fixture
def repo(tmp_path):
    path = tmp_path / "trunk"
    sandbox.create_trunk(path)
    return path


def _digests(repo):
    return {
        env: (pl.deployed(repo, env) or {}).get("digest") for env in ("dev", "test", "acc", "prod")
    }


def _commit_tm_change(repo, old, new, message):
    target = repo / "tm/sap_sync.py"
    target.write_text(target.read_text(encoding="utf-8").replace(old, new), encoding="utf-8")
    git(repo, "commit", "-qam", message)


def test_one_build_reaches_all_envs_only_after_approvals(repo):
    pl.run(repo, set(), "pass", None, force=False)
    assert _digests(repo)["acc"] is None  # waiting for the Quality Lead
    pl.approve(repo, "acc")
    pl.approve(repo, "prod")
    digests = _digests(repo)
    assert len(set(digests.values())) == 1 and None not in digests.values()
    assert git(repo, "rev-parse", "env/prod") == git(repo, "rev-parse", "main")


def test_tosca_failure_keeps_acc_and_prod_untouched(repo):
    pl.run(repo, {"acc", "prod"}, "pass", None, force=False)
    before = _digests(repo)
    _commit_tm_change(repo, "SAP_TIMEOUT_SECONDS = 30", "SAP_TIMEOUT_SECONDS = 45", "SAP: 45s")
    with pytest.raises(SystemExit):
        pl.run(repo, {"acc", "prod"}, "fail", None, force=False)
    after = _digests(repo)
    assert after["test"] != before["test"]
    assert after["acc"] == before["acc"] and after["prod"] == before["prod"]


def test_failed_prod_smoke_test_rolls_back_to_the_previous_bytes(repo):
    pl.run(repo, {"acc", "prod"}, "pass", None, force=False)
    good = _digests(repo)["prod"]
    _commit_tm_change(repo, "SAP_TIMEOUT_SECONDS = 30", "SAP_TIMEOUT_SECONDS = 45", "SAP: 45s")
    with pytest.raises(SystemExit):
        pl.run(repo, {"acc", "prod"}, "pass", "prod", force=False)
    assert _digests(repo)["prod"] == good
    assert _digests(repo)["acc"] != good


def test_docs_only_change_does_not_start_a_run(repo, capsys):
    pl.run(repo, {"acc", "prod"}, "pass", None, force=False)
    (repo / "docs").mkdir()
    (repo / "docs/runbook.md").write_text("# SAP timeouts\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "Docs: SAP timeout runbook")
    pl.run(repo, {"acc", "prod"}, "pass", None, force=False)
    assert "only docs changed" in capsys.readouterr().out
    assert len(pl.builds(repo)) == 1
    _commit_tm_change(repo, "SAP_TIMEOUT_SECONDS = 30", "SAP_TIMEOUT_SECONDS = 45", "SAP: 45s")
    pl.run(repo, {"acc", "prod"}, "pass", None, force=False)
    assert len(pl.builds(repo)) == 2


def test_failing_unit_test_stops_before_build(repo):
    target = repo / "tm/quality.py"
    target.write_text(
        target.read_text(encoding="utf-8").replace('"LBL"', '"LABEL"'), encoding="utf-8"
    )
    git(repo, "commit", "-qam", "break the label code")
    with pytest.raises(SystemExit):
        pl.run(repo, {"acc", "prod"}, "pass", None, force=False)
    assert pl.builds(repo) == []


def test_flag_change_alters_behaviour_without_a_deploy(repo):
    pl.run(repo, {"acc", "prod"}, "pass", None, force=False)
    digest = _digests(repo)["prod"]
    ok, out = pl.call(repo, "prod", "quality.map_defect_category", ["cosmetic"])
    assert not ok and "KeyError" in out
    overrides = pl._env_dir(repo, "prod") / "overrides.json"
    pl._write_json(overrides, {"FEATURE_CQ_COSMETIC_CATEGORY": "true"})
    pl._write_json(
        pl._env_dir(repo, "prod") / "settings.json",
        pl.settings_for(repo, git(repo, "rev-parse", "env/prod"), "prod"),
    )
    assert pl.call(repo, "prod", "quality.map_defect_category", ["cosmetic"]) == (True, "'COS'")
    assert _digests(repo)["prod"] == digest
    assert "FEATURE_CQ_COSMETIC_CATEGORY` = `true`" in pl.release_notes(repo, "prod")


def test_pipeline_yaml_builds_once_and_deploys_the_same_artifact_everywhere():
    pipelines = DAY2 / "pipelines"
    solution = yaml.safe_load((pipelines / "azure-pipelines.yml").read_text(encoding="utf-8"))
    stages = [s["stage"] for s in solution["stages"]]
    assert stages == ["Validate", "Build", "Dev", "Test", "Acc", "Prod"]
    deploy_stages = solution["stages"][2:]
    assert all(s["jobs"][0]["template"] == "templates/deploy-function.yml" for s in deploy_stages)
    assert "refs/heads/main" in solution["stages"][1]["condition"]

    template_text = (pipelines / "templates/deploy-function.yml").read_text(encoding="utf-8")
    yaml.safe_load(template_text)
    assert "artifact: tm-app" in template_text
    assert "pip install" not in template_text  # deploy stages never build
    yaml.safe_load((pipelines / "azure-pipelines.starter.yml").read_text(encoding="utf-8"))

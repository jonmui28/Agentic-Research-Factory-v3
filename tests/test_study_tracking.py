import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from research_factory import study_tracking as studies
from research_factory import tracking
from research_factory.cli import build_parser


HOST = "https://tracking.test"


@pytest.fixture
def hosted(monkeypatch):
    monkeypatch.setattr(tracking, "installation_uri", lambda: HOST)
    monkeypatch.setattr(tracking, "_assert_server", lambda uri: None)
    client = Mock()
    client.get_experiment_by_name.return_value = None
    client.create_experiment.return_value = "27"
    client.create_run.return_value.info.run_id = "new"
    client.search_runs.return_value = []
    monkeypatch.setattr(tracking, "_mlflow_client", lambda uri: client)
    return client


def test_coordinator_default_and_private_worker(tmp_path, hosted):
    experiment = tracking.prepare_tracking(tmp_path, "example")
    assert experiment.remote_uri == HOST and experiment.metrics_only
    assert not (tmp_path / "mlflow").exists()
    hosted.reset_mock()
    local = tracking.prepare_tracking(tmp_path, "example", private=True)
    assert local.remote_uri is None
    assert (tmp_path / "mlflow").is_dir()


def test_legacy_loopback_preserves_name(tmp_path, hosted):
    (tmp_path / "research-factory.toml").write_text(
        '[project]\nexperiment_id="steel"\n[mlflow]\ntracking_uri="http://127.0.0.1:5002"\n'
        'experiment_name="Steel strength"\n', encoding="utf-8")
    assert tracking.project_tracking(tmp_path) == tracking.SharedTracking(HOST, "Steel strength")


def test_missing_host_does_not_publish(tmp_path, monkeypatch):
    monkeypatch.setattr(tracking, "installation_uri", lambda: None)
    with pytest.raises(RuntimeError, match="MLflow"):
        studies.publish_study(tmp_path, "study", "run", {"x": 1})
    assert not (tmp_path / "mlflow-receipts").exists()


@pytest.mark.parametrize("bad", [{"x": float("nan")}, {"bad": "a note"}, {"x": True}, {}, {"bad/key": 1}])
def test_only_finite_scores(tmp_path, hosted, bad):
    with pytest.raises(ValueError):
        studies.publish_study(tmp_path, "study", "arm", bad)
    hosted.create_run.assert_not_called()


def test_custom_completion_verifies_and_retry_reuses_run(tmp_path, hosted):
    study = tmp_path / "demo"
    study.mkdir()
    args = build_parser().parse_args(["tracking", "study", str(study), "--", "run.py", "arg"])
    def worker(argv):
        assert argv == [sys.executable, "run.py", "arg"]
        (study / "hosted-metrics.json").write_text('{"arm":{"mae":3.5}}')
        return 0

    def saved(run_id):
        info = SimpleNamespace(run_id=run_id, status="FINISHED", experiment_id="27")
        tags = hosted.create_run.call_args.kwargs["tags"]
        return SimpleNamespace(info=info, data=SimpleNamespace(tags=tags, metrics={"mae": 3.5}))

    hosted.get_run.side_effect = saved
    with patch.object(subprocess, "call", worker):
        assert args.handler(args) == 0
    hosted.search_runs.return_value = [saved("new")]
    receipts = studies.sync_studies(tmp_path)
    assert receipts[0]["verified"] and receipts[0]["run"] == "new"
    assert len(list(study.rglob("mlflow-receipts/*/*.json"))) == 1
    hosted.create_run.assert_called_once()
    hosted.log_batch.assert_called_once()
    hosted.log_artifact.assert_not_called()


def test_reject_wrong_server_values(tmp_path, hosted):
    hosted.get_run.return_value.info.status = "FINISHED"
    hosted.get_run.return_value.info.experiment_id = "27"
    hosted.get_run.return_value.data.tags.get.side_effect = lambda key: hosted.create_run.call_args.kwargs["tags"][key]
    hosted.get_run.return_value.data.metrics = {"mae": 4.5}
    with pytest.raises(RuntimeError, match="verification"):
        studies.publish_study(tmp_path, "example", "arm", {"mae": 3.5})
    assert not (tmp_path / "mlflow-receipts").exists()


def test_failed_custom_driver_does_not_publish(tmp_path, monkeypatch, hosted):
    monkeypatch.setattr(subprocess, "call", lambda argv: 7)
    args = build_parser().parse_args(["tracking", "study", str(tmp_path), "--", "run.py"])
    assert args.handler(args) == 7
    hosted.create_experiment.assert_not_called()


def test_incomplete_scorecard_blocked(tmp_path, hosted):
    (tmp_path / "all-locked.json").write_text("{}")
    (tmp_path / "plan.json").write_text('{"problems":["steel"],"arms":["planned"]}')
    (tmp_path / "scores.csv").write_text("dataset,arm,score\n")
    with pytest.raises(ValueError, match="Incomplete"):
        studies.publish_folder(tmp_path)
    hosted.create_run.assert_not_called()


def test_remote_conflict_stops_before_writes(tmp_path, hosted):
    other = tracking.SharedTracking("https://other.example.org", "foreign")
    with pytest.raises(ValueError, match="hosted destination"):
        tracking.prepare_tracking(tmp_path, "study", shared=other)
    hosted.create_run.assert_not_called()


def test_loopback_unconfigured_installation_stays_local(tmp_path, monkeypatch):
    monkeypatch.setattr(tracking, "installation_uri", lambda: None)
    assert tracking.project_tracking(tmp_path) is None


def test_no_silent_sqlite_on_outage(tmp_path, hosted, monkeypatch):
    def offline(uri):
        raise RuntimeError("server offline")

    monkeypatch.setattr(tracking, "_assert_server", offline)
    with pytest.raises(RuntimeError, match="offline"):
        tracking.prepare_tracking(tmp_path, "steel")
    assert not (tmp_path / "mlflow").exists()


def test_study_sync_ignores_raw_jobs_and_unregistered_files(tmp_path, hosted):
    folder = tmp_path / "unreviewed"
    folder.mkdir()
    (folder / "results.json").write_text('{"observations":{"private":3.5}}')
    (folder / "scores.csv").write_text("name,score\\n")
    assert studies.sync_studies(tmp_path) == []
    hosted.create_run.assert_not_called()


def test_reject_manifest_overriding_trial_evidence(tmp_path, hosted):
    for name in ["plan.json", "hosted-metrics.json", "scores.csv"]:
        (tmp_path / name).write_text("{}")
    with pytest.raises(ValueError, match="override"):
        studies.publish_folder(tmp_path)
    hosted.create_run.assert_not_called()

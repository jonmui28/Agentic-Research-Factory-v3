"""Compatibility baseline from 12de6a7. No external model or tracking service."""
import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

import test_generic_campaign as legacy
from test_research_planner import run_cli, ADVICE, plan_for
from research_factory import generic_campaign as campaigns, tracking
from research_factory.approval import sha256_file
from research_factory.role_contracts import ResearchPlan
from research_factory.model_roles import locked_agents

FIXTURES = Path(__file__).parent / "fixtures" / "v3b"


def test_saved_plan(tmp_path, monkeypatch):
    saved = json.loads((FIXTURES / "plan.json").read_bytes())
    assert ResearchPlan.model_validate(saved["research_plan"]).assignments[0].role == "evidence_synthesis"
    snapshot = json.loads((FIXTURES / "agents.json").read_bytes())
    assert snapshot["roles"]["evidence_synthesis"]["input_schema"] == "specialist-input.v1"
    # Exact hashes depend on checkout line endings. Never rewrite a historical lock.
    with locked_agents():
        for flags in ([], ["--skill-rounds", "0"]):
            code, _, plan = run_cli(tmp_path, monkeypatch, [plan_for("evidence_synthesis"), ADVICE],
                                    "plan", "--question", "Which studies apply?", *flags)
            assert code == 0
            assert {k: plan[k] for k in saved} == saved
    assert not (tmp_path / "runs").exists()


def sample_campaign(tmp_path, monkeypatch, fixed):
    path = legacy.GenericCampaignTests()._project(tmp_path)
    charter = json.loads((FIXTURES / "charter.json").read_bytes())
    if fixed:
        charter["policy"] = {"type": "fixed_schedule", "schedule": [{"x2": .4}, {"x2": .9}], "seed": 4}
    path.write_text(json.dumps(charter))
    root = path.parents[1]
    monkeypatch.setattr("builtins.input", lambda _: campaigns.approval_phrase(charter, sha256_file(path)))
    experiment = MagicMock()
    records = {}

    def start(key, tags):
        record = records[key] = MagicMock()
        record.info.status, record.data.tags = "FINISHED", tags
        context = MagicMock()
        log = context.__enter__.return_value
        log.run_id, log.remote_uri = key, None
        return context

    experiment.run.side_effect = start
    monkeypatch.setattr(tracking, "recorded_client", lambda *_: records)
    monkeypatch.setattr(tracking, "get_run", lambda client, key: client[key])
    monkeypatch.setattr(tracking, "prepare_tracking", lambda *a, **k: experiment)
    campaigns.approve_charter(path, root)
    return path, root


@pytest.mark.parametrize("fixed", [True, False])
def test_restart_at_boundary_and_fail_closed_mid_measurement(tmp_path, monkeypatch, fixed):
    def run(folder, split):
        path, root = sample_campaign(tmp_path / folder, monkeypatch, fixed)
        if split:
            assert campaigns.run_campaign(path, root, 1)["completed_steps"] == 1
        status = campaigns.run_campaign(path, root, 2)
        assert status["status"] == "complete" and status["total_measurements"] == 4
        steps = root / "runs/_campaigns/test-campaign/steps"
        return [json.loads(p.read_bytes()) for p in sorted(steps.glob("*/request.json"))]

    whole = run("whole", False)
    assert whole == run("split", True)
    assert [r["measurement_id"] for r in whole] == ["test-campaign:1", "test-campaign:2"]
    path, root = sample_campaign(tmp_path / "unsafe", monkeypatch, fixed)
    campaigns._append(root, campaigns.load_charter(path, root), {"type": "started", "step": 1})
    assert campaigns.run_campaign(path, root, 1)["status"] == "interrupted"

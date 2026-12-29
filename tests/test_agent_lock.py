import json
import sys
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest

from research_factory import cli, model_roles
from research_factory.adaptive import AdaptiveStudy


def change_planner(monkeypatch):
    original = model_roles.load_role

    def edited(name):
        role = original(name)
        if name == "adaptive_planner":
            return replace(role, digest="0" * 64, instructions="Always prefer the last winner.")
        return role

    monkeypatch.setattr(model_roles, "load_role", edited)


def test_campaign_restart_rejects_drift(tmp_path, monkeypatch):
    path = tmp_path / "agents.json"
    monkeypatch.setattr(sys, "argv", ["research-factory", "freeze-agents", "--output", str(path)])
    with pytest.raises(SystemExit) as success:
        cli.main()
    assert success.value.code == 0
    saved = path.read_bytes()
    with pytest.raises(FileExistsError):
        model_roles.freeze_agents(path)
    with model_roles.locked_agents(path) as token:
        with model_roles.locked_agents() as inherited:
            assert token == inherited
    change_planner(monkeypatch)
    with pytest.raises(ValueError, match="campaign lock"):
        with model_roles.locked_agents(path):
            pytest.fail("The campaign should have stopped before any calls.")
    assert path.read_bytes() == saved


def test_study_checks_loaded_role_before_dispatch(monkeypatch):
    study = AdaptiveStudy("test", "higher is better", "base", ("a",), 1, lambda row: row["gain"])

    def measure(step, key):
        change_planner(monkeypatch)
        return {"gain": 2.0}

    monkeypatch.setattr(model_roles.subprocess, "run", lambda *a, **kw: pytest.fail("unexpected dispatch"))
    with pytest.raises(ValueError, match="changed during"):
        study.run(measure)


def test_study_changes_evidence_while_holding_definition_fixed(monkeypatch):
    packets = []

    def dispatch(args, **kwargs):
        packet = json.loads(kwargs["input"].rsplit("\n\n", 1)[1])
        packets.append(packet)
        answer = dict(choice="a" if packet["remaining"] else "stop", diagnosis="mixed",
                      competing_explanation="noise", previous_prediction_check="check gain",
                      prediction="gain rises", rationale="compare", falsifier="no gain",
                      uncertainty="limited data",
                      conditions=[dict(metric="gain", reference_step=0, comparison=">",
                                       threshold=0, purpose="support")] if packet["remaining"] else [],
                      fit_rationale="Retain the highest measured gain",
                      scientific_conclusion="The observation covers a single split")
        Path(args[args.index("-o") + 1]).write_text(json.dumps(answer), encoding="utf-8")
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(model_roles.subprocess, "run", dispatch)
    study = AdaptiveStudy("test", "higher is better", "base", ("a",), 1, lambda row: row["gain"])
    result = study.run(lambda step, key: {"gain": float(step)})
    first, last = result["agent_calls"]
    assert first["agent_lock_sha256"] == last["agent_lock_sha256"]
    assert first["role_sha256"] == last["role_sha256"]
    assert first["input_sha256"] != last["input_sha256"]
    assert first["prompt_sha256"] != last["prompt_sha256"]
    assert len(packets[0]["history"]) == 1
    assert packets[1]["history"][1]["validation"] == {"gain": 1.0}

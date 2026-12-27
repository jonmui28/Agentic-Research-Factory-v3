"""Offline regression coverage for isolated measurement repairs."""

import json
from copy import deepcopy

import pytest

from research_factory import follow_up, proposals


def replay(tmp_path, monkeypatch, *, budget=2, unlocked=True, change=None, ready=True):
    snapshot = proposals._snapshot({
        "schema_version": 1, "source": "replay", "question": "What is the mean?",
        "remaining_measurements": budget, "actions": [], "context": {},
        "evidence": [{"id": "m1", "kind": "measurement", "details": {"measurement_id": "job1"}}],
    })
    defect = "The sum was divided by the wrong count."
    analysis = {
        "evidence_sufficiency": "incomplete",
        "findings": [{"claim": "Contested ranking", "claim_type": "interpretation", "evidence_ids": ["m1"]}],
        "uncertainties": [defect], "competing_explanations": [],
    }
    review = {
        "verdict": "revise", "issues": [{"category": "incorrect_calculation", "severity": "major",
                                        "explanation": defect, "evidence_ids": ["m1"]}],
        "requested_changes": ["Withdraw the ranking."], "unresolved_questions": [],
    }
    scope = {
        "measurement_id": "job1", "analyst_quote": defect, "reviewer_quote": defect,
        "defect": defect, "correction": "Count the included items.", "independent_check": "Check by hand summation.",
        "withheld_claim": "The first group wins.",
    }
    if change:
        scope.update(change)
    assessment = {"reason": "The denominator is checkable.", "repair": scope if change != {} else None}
    design = {"methods": ["Recompute mean"], "controls": ["Manual check"], "primary_metric": "mean",
              "measurement_budget": 1, "stopping_rule": "Stop after the check."}
    plan_review = {"verdict": "ready" if ready else "revise", "findings": ["Check the denominator."],
                   "requested_changes": [] if ready else ["Improve the control."], "unresolved_questions": []}
    roles = []

    def invoke(role, payload, trace):
        roles.append(role)
        return deepcopy({"results_analyst": analysis, "results_analysis_reviewer": review,
                         "repair_referee": assessment, "experimental_designer": design,
                         "plan_reviewer": plan_review}[role])

    monkeypatch.setattr(proposals, "invoke_role", invoke)
    path, record = proposals.propose(lambda: snapshot, tmp_path, open_proposals=unlocked, max_iterations=1)
    return path, record, roles


def test_repair_quarantines_analysis_and_requires_a_reviewed_design(tmp_path, monkeypatch):
    path, record, roles = replay(tmp_path, monkeypatch)
    assert record["status"] == "repair_only", record.get("error")
    assert roles == ["results_analyst", "results_analysis_reviewer"] * 2 + [
        "repair_referee", "experimental_designer", "plan_reviewer"]
    assert record["analysis_review"]["verdict"] == "revise"
    assert record["execution_authorized"] is False
    assert record["decision"]["evidence_ids"] == ["m1"]
    assert "Contested ranking" not in path.with_suffix(".md").read_text(encoding="utf-8")
    assert "findings" not in proposals.follow_up_context(record)
    follow_up._accepted_proposal(path)
    design = json.loads(path.with_name("repair-design.json").read_text(encoding="utf-8"))
    assert design["design"] == record["iterations"][-1]["design"]
    assert design["review"] == record["iterations"][-1]["review"]
    assert not design["execution_authorized"]
    with pytest.raises(ValueError, match="reviewed repair design"):
        follow_up.prepare(path, tmp_path / "sample.txt", "data", None, tmp_path / "followup")


@pytest.mark.parametrize("options", [
    {"budget": 0}, {"unlocked": False}, {"change": {}}, {"change": {"measurement_id": "unknown"}},
    {"change": {"analyst_quote": "Invented analyst text"}}, {"change": {"reviewer_quote": "Invented review text"}},
    {"ready": False},
])
def test_unresolved_analysis_cannot_unlock_science(tmp_path, monkeypatch, options):
    _, record, roles = replay(tmp_path, monkeypatch, **options)
    assert record["status"] in {"rejected", "needs_revision"}
    assert not record["execution_authorized"]
    assert "next_step_proposer" not in roles
    if "budget" in options or "unlocked" in options:
        assert "repair_referee" not in roles


def test_preparation_revalidates_scope_and_cost(tmp_path, monkeypatch):
    path, record, _ = replay(tmp_path, monkeypatch)
    for field, value in [("execution_authorized", True), ("open_proposals", False), ("analysis_reviews", [])]:
        path.write_text(json.dumps({**record, field: value}), encoding="utf-8")
        with pytest.raises(ValueError):
            follow_up._accepted_proposal(path)
    record["iterations"][-1]["design"]["measurement_budget"] = 2
    path.write_text(json.dumps(record), encoding="utf-8")
    with pytest.raises(ValueError):
        follow_up._accepted_proposal(path)

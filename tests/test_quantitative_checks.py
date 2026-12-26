import json
from pathlib import Path

import pytest

from research_factory.cli import build_parser
from research_factory.proposals import _digest
from research_factory.quantitative_checks import CalculationPlan, calculation_digest, evaluate_calculations
from research_factory.role_contracts import Evidence


def evidence():
    return {
        "schema_version": 1, "source": "replay", "question": "Was the minimum gain met?",
        "remaining_measurements": 0, "context": {},
        "evidence": [
            {"id": "record", "kind": "comparison", "details": {"correct": [155, 157], "total": 200}},
            {"id": "protocol", "kind": "diagnostic", "details": {"minimum_gain": 6}},
        ],
        "actions": [],
    }


def plan():
    gain = {"calculation_id": "gain"}
    return {"schema_version": 1, "recipes": [
        {"id": "gain", "operation": "difference", "unit": "correct readings", "inputs": [
            {"evidence_id": "record", "path": ["correct", 1]},
            {"evidence_id": "record", "path": ["correct", 0]},
        ]},
        {"id": "gain_percent", "operation": "percent", "unit": "percentage points", "inputs": [
            gain, {"evidence_id": "record", "path": ["total"]},
        ]},
        {"id": "met", "operation": "gte", "unit": "boolean", "inputs": [
            gain, {"evidence_id": "protocol", "path": ["minimum_gain"]},
        ]},
    ]}


def test_exact_arithmetic_and_transitive_provenance():
    snapshot = Evidence.model_validate(evidence())
    digest = _digest(snapshot)
    result = evaluate_calculations(snapshot, CalculationPlan.model_validate(plan()), digest)
    assert result["evidence_sha256"] == digest
    assert [calc["value"] for calc in result["results"]] == [2, 1, False]
    assert result["results"][2]["evidence_ids"] == ["record", "protocol"]
    assert result["results"][1]["exact"] == "1"
    assert calculation_digest(result) == calculation_digest(json.loads(json.dumps(result)))


@pytest.mark.parametrize(("operation", "inputs", "message"), [
    ("mean", [{"evidence_id": "record", "path": ["correct", 7]}], "Missing field"),
    ("mean", [{"calculation_id": "met"}], "forward calculation reference"),
    ("percent", [{"evidence_id": "record", "path": ["total"]}] * 2, None),
    ("count", [{"evidence_id": "record", "path": []}] * 2, "distinct whole evidence records"),
])
def test_calculation_rejects_bad_operands(operation, inputs, message):
    snapshot = Evidence.model_validate(evidence())
    request = {"schema_version": 1, "recipes": [
        {"id": "test", "operation": operation, "unit": "unit", "inputs": inputs},
    ]}
    parsed = CalculationPlan.model_validate(request)
    if message:
        with pytest.raises(ValueError, match=message):
            evaluate_calculations(snapshot, parsed, _digest(snapshot))
    else:
        assert evaluate_calculations(snapshot, parsed, _digest(snapshot))["results"][0]["value"] == 100


def test_proposal_cli_records_and_shares_checked_arithmetic(tmp_path, monkeypatch):
    evidence_path = tmp_path / "evidence.json"
    plan_path = tmp_path / "plan.json"
    evidence_path.write_text(json.dumps(evidence()), encoding="utf-8")
    plan_path.write_text(json.dumps(plan()), encoding="utf-8")
    calls = []
    responses = {
        "results_analyst": {
            "evidence_sufficiency": "adequate", "findings": [
                {"claim": "The gain was two correct readings.", "claim_type": "observation",
                 "evidence_ids": ["record"]},
            ], "uncertainties": [], "competing_explanations": [],
        },
        "results_analysis_reviewer": {
            "verdict": "accept", "issues": [], "requested_changes": [], "unresolved_questions": [],
        },
        "next_step_proposer": {"decision": {
            "action": "stop",
            "rationale": "Two additional correct readings is below the required six.",
            "evidence_ids": ["record", "protocol"],
        }},
    }

    def invoke(role, payload, trace):
        calls.append(payload["snapshot"]["context"]["checked_calculations"])
        return responses[role]

    monkeypatch.setattr("research_factory.proposals.invoke_role", invoke)
    output = tmp_path / "replays"
    args = build_parser().parse_args(["campaign", "propose", "--evidence", str(evidence_path),
                                     "--output-dir", str(output), "--calculations", str(plan_path)])
    assert args.handler(args) == 0
    destination, = output.iterdir()
    artifact = json.loads((destination / "calculations.json").read_text(encoding="utf-8"))
    assert len(calls) == 3 and all(payload == artifact["results"] for payload in calls)
    assert json.loads((destination / "evidence.json").read_text(encoding="utf-8")) == evidence()
    record = json.loads((destination / "proposal.json").read_text(encoding="utf-8"))
    assert record["checked_calculations_sha256"] == calculation_digest(artifact)
    assert record["execution_authorized"] is False
    assert Path(destination / "proposal.md").read_text(encoding="utf-8").find("Checked calculations") >= 0

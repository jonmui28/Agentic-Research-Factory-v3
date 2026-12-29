"""Test premeasurement registration and the handoff to the next experiment."""

from copy import deepcopy

import pytest

from research_factory.adaptive import AdaptiveStudy
from research_factory.condition_audit import evaluate_conditions
from research_factory.model_roles import load_role
from research_factory.role_contracts import AdaptiveDecision, EvidenceDecision


def condition(metric, comparison, threshold, purpose="support", reference_step=None):
    return dict(metric=metric, comparison=comparison, threshold=threshold,
                purpose=purpose, reference_step=reference_step)


def reply(choice, conditions):
    data = {field: "prior evidence" for field in AdaptiveDecision.model_fields}
    return dict(data, choice=choice, conditions=conditions,
                fit_rationale="Keep the lowest validation error",
                scientific_conclusion="Unresolved, both support criteria were required")


def test_locked_criteria_are_checked_before_next_choice_and_at_closure():
    assert load_role("adaptive_planner").metadata.output_schema == "adaptive-decision.v2"
    study = AdaptiveStudy("Model strength", "Lowest error", "base", ("a", "b"), 2,
                          lambda m: -m["mae"])
    packets = []
    tests = [condition("mae", "<", 74.5), condition("wins", ">=", 3),
             condition("mae", ">", 79, "challenge")]

    def decide(role, packet, trace):
        packets.append(deepcopy(packet))
        row = packet["history"][-1]
        if len(packets) == 1:
            assert "condition_audit" not in row
            return reply("a", tests)
        if len(packets) == 2:
            assert row["incumbent"] == "a"
            audit = row["condition_audit"]
            assert [check["status"] for check in audit["checks"]] == ["missed"] * 3
            assert audit["criterion_outcome"] == "unresolved"
            return reply("b", [condition("mae", "<", -1, reference_step=0),
                               condition("replicate_loss", "<", 74)])
        assert row["condition_audit"]["checks"][1]["status"] == "unmeasured"
        return reply("stop", [])

    result = study.run(lambda i, name: {"mae": [76.33, 75.18, 75.22][i], "wins": [0, 2, 1][i]},
                       decide)
    assert len(packets[0]["history"]) == 1
    assert "scientific_conclusion" not in packets[1]["history"][-1]
    assert result["selected"] == "a"
    assert result["history"][1]["proposal"]["conditions"] == tests
    final = result["history"][-1]
    assert final["fit_decision"]["selected"] == "a"
    assert final["scientific_conclusion"] == result["review"]["scientific_conclusion"]
    assert final["condition_audit"]["criterion_outcome"] == "unresolved"
    assert final["condition_audit"]["checks"][0]["status"] == "met"


def test_missing_reference_and_simultaneous_support_and_challenge():
    tests = [condition("auc", ">", .9), condition("auc", "<", .95, "challenge")]
    assert evaluate_conditions(tests, {"auc": .94}, {})["criterion_outcome"] == "unresolved"
    unknown = condition("auc", ">=", 0, reference_step=0)
    audit = evaluate_conditions([unknown], {"auc": .94}, {0: {"other": 4}})
    assert audit["checks"][0]["status"] == "unmeasured"


def test_boundary_and_independent_challenge():
    tests = [condition("auc", ">", .952), condition("auc", "<", .946, "challenge")]
    for auc in (.946, .9484, .952):
        assert evaluate_conditions(tests, {"auc": auc}, {})["criterion_outcome"] == "unresolved"
    assert evaluate_conditions(tests, {"auc": .945}, {})["criterion_outcome"] == "challenge"
    assert evaluate_conditions(tests, {"auc": .953}, {})["criterion_outcome"] == "support"
    relative = condition("loss", "==", -.1, reference_step=0)
    assert evaluate_conditions([relative], {"loss": .2}, {0: {"loss": .3}})["checks"][0]["status"] == "met"


def test_reject_invalid_commitments_before_measuring():
    measured = []
    study = AdaptiveStudy("Test", "Maximize gain", "base", ("a",), 1, lambda m: m["gain"])

    def measure(i, name):
        measured.append(name)
        return {"gain": 1.}

    with pytest.raises(ValueError, match="existing development measurement"):
        study.run(measure, lambda *_: reply("a", [condition("gain", ">", 0, reference_step=1)]))
    assert measured == ["base"]
    with pytest.raises(ValueError, match="at least one condition"):
        EvidenceDecision.model_validate(reply("a", []))
    with pytest.raises(ValueError, match="closing review"):
        EvidenceDecision.model_validate(reply("stop", [condition("gain", ">", 0)]))
    with pytest.raises(ValueError):
        EvidenceDecision.model_validate(reply("a", [condition("gain", ">", float("nan"))]))


def test_analyst_checks_survive_review_and_require_known_evidence():
    from research_factory.proposals import _check_analysis
    from research_factory.role_contracts import Evidence, AnalysisReviewInput, ResultsAnalysis

    assert load_role("results_analyst").metadata.output_schema == "research-analysis.v3"
    snapshot = Evidence.model_validate(dict(
        schema_version=1, source="replay", question="Did grouping help?", remaining_measurements=0,
        context={}, actions=[], evidence=[dict(id="m", kind="measurement", details={"wins": 2})]))
    result = dict(evidence_sufficiency="incomplete", findings=[], uncertainties=["few folds"],
                  competing_explanations=["variation"], condition_checks=[
                      dict(condition="wins >= 3", status="missed", evidence="2 wins", evidence_ids=["m"])],
                  fit_decision=None, scientific_conclusion=dict(claim="Unresolved",
                      claim_type="interpretation", evidence_ids=["m"]))
    checked = _check_analysis(result, {"m"}, snapshot)
    packet = AnalysisReviewInput(snapshot=snapshot, analysis=checked)
    assert packet.model_dump(mode="json")["analysis"] == result
    result["condition_checks"][0]["evidence_ids"] = ["unknown"]
    with pytest.raises(ValueError, match="evidence"):
        _check_analysis(result, {"m"}, snapshot)
    result["condition_checks"][0]["status"] = "almost"
    with pytest.raises(ValueError):
        ResultsAnalysis.model_validate(result)

"""Numerical and policy checks for the independent forecast gate (no model calls)."""
import json
from unittest.mock import patch

import pytest

from research_factory.cli import build_parser
from research_factory.forecast_review import comparisons, review_revision
from research_factory.role_contracts import ForecastPacket


def sample():
    return {
        "question": "Which sample crosses the tolerance?", "unit": "percent",
        "lower": 0, "upper": 100, "boundary": 50, "rationale": "A common positive residual.",
        "measurements": [
            {"id": "b", "group": "hot", "condition": "T1", "original": 75, "observed": 2},
            {"id": "a", "group": "cold", "condition": "T2", "original": 20, "observed": 40},
        ],
        "pending": [
            {"id": "c", "group": "cold", "condition": "T3", "original": 40, "previous": 42, "proposed": 62},
            {"id": "d", "group": "cold", "condition": "T4", "original": 97, "previous": 93, "proposed": 98},
        ],
    }


def assessment(row, decision="adopt", cited=("a",)):
    return {"id": row, "decision": decision, "measurement_ids": list(cited),
            "comparison": "Compare the original, revised and offset forecasts.",
            "transfer_reason": "Same processing conditions, shared measurement bias plausible.",
            "boundary_justification": "Threshold is sensitive to the shared error.",
            "reversal_test": "Measure the composition at T3 and check for a negative residual."}


def answer():
    return {"assessments": [assessment("d"), assessment("c")]}


def test_correct_locked_original_by_group_and_clip():
    data = sample()
    data["measurements"].append({"id": "e", "group": "cold", "condition": "T0",
                                 "original": 90, "observed": 80})
    data["pending"].append({"id": "f", "group": "separate", "condition": "T5",
                            "original": 30, "previous": 33, "proposed": 34})
    a, b, c = comparisons(ForecastPacket.model_validate(data)).comparisons
    assert (a.correction, a.shift_from_original, a.shift_from_previous, a.gap_to_correction) == (45, 22, 20, 17)
    assert a.changes_winner and not b.changes_winner
    assert b.correction == 100
    assert c.correction == 30


def test_cli_holds_one_point_switch_and_saves_review(tmp_path, capsys):
    path = tmp_path / "case.json"
    path.write_text(json.dumps(sample()), encoding="utf-8")
    args = build_parser().parse_args(["forecast", "review", "--packet", str(path), "--output-dir", str(tmp_path)])
    with patch("research_factory.model_roles.invoke_role", return_value=answer()) as call:
        assert args.handler(args) == 0
        printed = json.loads(capsys.readouterr().out)
        assert args.handler(args) == 0
        call.assert_called_once()
        assert call.call_args.args[0] == "forecast_reviewer"
        assert call.call_args.args[2]["historical"]
        record = json.loads((tmp_path / "review.json").read_bytes())
        assert record["effective"] == printed["effective"]
        assert record["effective"][0]["value"] == 42 and record["effective"][0]["guard"]
        assert record["effective"][1]["value"] == 98
        assert record["review"]["assessments"][1]["decision"] == "adopt"
        data = sample()
        data["pending"][0]["proposed"] = 61
        with pytest.raises(ValueError, match="another revision"):
            review_revision(ForecastPacket.model_validate(data), tmp_path)
        record["effective"][0]["value"] = 62
        (tmp_path / "review.json").write_text(json.dumps(record), encoding="utf-8")
        with pytest.raises(ValueError, match="does not match"):
            args.handler(args)


@pytest.mark.parametrize("second_group,condition,switched", [
    ("cold", "T1", True), ("cold", "T2", False), ("hot", "T1", False),
])
def test_boundary_needs_distinct_cited_conditions_in_same_group(tmp_path, second_group, condition, switched):
    data = sample()
    data["measurements"][0].update(group=second_group, condition=condition)
    result = {"assessments": [assessment("c", cited=("a", "b")), assessment("d", "retain")]}
    with patch("research_factory.model_roles.invoke_role", return_value=result):
        locked = review_revision(ForecastPacket.model_validate(data), tmp_path)
    first, second = locked["effective"]
    assert first["value"] == (62 if switched else 42)
    assert (first["guard"] is None) == switched
    assert second["value"] == 93


@pytest.mark.parametrize("edits", [
    {"id": "d"}, {"id": "a"}, {"proposed": -1}, {"previous": 113}, {"original": 101},
    {"original": float("nan")}, {"outcome": 63}, {"group": " "},
])
def test_reject_leakage_invalid_inputs_and_duplicate_rows(tmp_path, edits):
    raw = sample()
    raw["pending"][0].update(edits)
    with patch("research_factory.model_roles.invoke_role") as agent, pytest.raises(ValueError):
        review_revision(ForecastPacket.model_validate(raw), tmp_path)
    agent.assert_not_called()


@pytest.mark.parametrize("edits", [
    {"id": "c"}, {"id": "nonexistent"}, {"measurement_ids": ["b"]},
    {"measurement_ids": ["unknown"]}, {"transfer_reason": ""}, {"reversal_test": " "},
])
def test_invalid_reviews_fail_closed(tmp_path, edits):
    result = answer()
    result["assessments"][0].update(edits)
    with patch("research_factory.model_roles.invoke_role", return_value=result), pytest.raises(ValueError):
        review_revision(ForecastPacket.model_validate(sample()), tmp_path)
    assert not (tmp_path / "review.json").exists()


def test_boundary_justification_and_latest_measurement_required(tmp_path):
    data = sample()
    data["measurements"][0]["group"] = "cold"
    packet = ForecastPacket.model_validate(data)
    reply = answer()
    reply["assessments"][1]["boundary_justification"] = ""
    with patch("research_factory.model_roles.invoke_role", return_value=reply), pytest.raises(ValueError, match="boundary"):
        review_revision(packet, tmp_path)
    reply["assessments"][1] = assessment("c", cited=("b",))
    with patch("research_factory.model_roles.invoke_role", return_value=reply), pytest.raises(ValueError, match="newest"):
        review_revision(packet, tmp_path)

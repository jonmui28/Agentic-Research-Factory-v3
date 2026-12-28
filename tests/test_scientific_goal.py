"""Offline end-to-end checks for study setup, policy and locked sequential updates."""

import json
from unittest.mock import patch

import pytest

from research_factory.cli import build_parser
from research_factory.planning import draft_design
from research_factory.role_contracts import ResearchRequest, ScientificGoal
from research_factory.scientific_goal import goal_context


GOAL = """[project]
experiment_id = "thermal"
[scientific_goal]
target = "Time to onset under each specified protocol across all batches"
unit = "s"
criterion = "Evaluate absolute errors on withheld batches and report uncertainty."
lower = 0
"""
THRESHOLD = """
[scientific_goal.decision]
kind = "threshold"
boundary = 12
tie = "unresolved"
rationale = "The sampling window closes at 12 seconds."
"""
COMPARE = """
[scientific_goal.decision]
kind = "compare"
alternatives = ["b", "c", "d"]
direction = "minimize"
tolerance = 0.1
rationale = "Choose the shortest time distinguishable at the instrument resolution."
"""
UPDATE = {"measurement_id": "a", "observed": 15, "proposed": {"b": 16, "c": 13, "d": 12},
          "rationale": "Delayed onset under the reference condition suggests a shared timing error."}


def cli(root, *args):
    parsed = build_parser().parse_args(["forecast", *args, "--project-dir", str(root), "--study", "onset"])
    assert parsed.handler(parsed) == 0


def start(root, policy=""):
    (root / "research-factory.toml").write_text(GOAL + policy, encoding="utf-8")
    grid = root / "grid.json"
    grid.write_text(json.dumps({"rows": [
        {"id": name, "group": "common", "condition": name, "original": value}
        for name, value in zip("abcd", [10, 8, 9, 11], strict=True)
    ]}))
    cli(root, "start", "--grid", str(grid))
    return root / "runs" / "forecasts" / "onset"


def review(root, update=UPDATE, number=1):
    path = root / "update.json"
    path.write_text(json.dumps(update))
    cli(root, "review", "--packet", str(path), "--round", str(number))
    return json.loads((root / "runs" / "forecasts" / "onset" / f"round-{number:04d}" / "review.json").read_bytes())


@pytest.fixture
def reviewer():
    def respond(role, payload, trace):
        assert role == "forecast_reviewer"
        packet = payload["packet"]
        return {"assessments": [
            {"id": row["id"], "decision": "adopt", "measurement_ids": [m["id"] for m in packet["measurements"]],
             "comparison": "Check the original and the group offset.", "transfer_reason": "Shared response lag.",
             "boundary_justification": "Check timing resolution." if packet["goal"]["decision"] else "",
             "reversal_test": "A faster replicate would reverse the update."}
            for row in packet["pending"]
        ]}
    with patch("research_factory.model_roles.invoke_role", side_effect=respond) as agent:
        yield agent


def test_estimation_preserves_history_without_forcing_a_decision(tmp_path, reviewer):
    directory = start(tmp_path)
    assert json.loads((directory / "start.json").read_bytes())["definition"]["goal"] == goal_context(tmp_path)["scientific_goal"]
    with pytest.raises(FileExistsError):
        start(tmp_path)
    first = review(tmp_path)
    assert first["conclusions"] == {}
    assert first["effective"][0]["value"] == 16
    assert review(tmp_path) == first
    assert reviewer.call_count == 1
    second = review(tmp_path, dict(UPDATE, measurement_id="b", proposed={"c": 14, "d": 15}), 2)
    packet = second["input"]["packet"]
    assert [m["id"] for m in packet["measurements"]] == ["a", "b"]
    assert packet["pending"][0]["original"] == 9
    assert packet["pending"][0]["previous"] == 13
    assert reviewer.call_count == 2


@pytest.mark.parametrize("policy, expected", [
    (THRESHOLD, {"b": "above", "c": "above", "d": None}),
    (THRESHOLD + "min_conditions = 2\n", {"b": None, "c": None, "d": None}),
    (COMPARE, {"winner": "d"}),
])
def test_problem_controls_decisions_separately_from_adoption(tmp_path, reviewer, policy, expected):
    start(tmp_path, policy)
    result = review(tmp_path)
    assert result["conclusions"]["effective"] == expected
    assert result["effective"][0]["value"] == 16
    if "min_conditions" in policy:
        second = review(tmp_path, dict(UPDATE, measurement_id="b", proposed={"c": 14, "d": 15}), 2)
        assert second["conclusions"]["effective"] == {"c": "above", "d": "above"}


def test_all_alternatives_and_effective_values_count(tmp_path, reviewer):
    start(tmp_path, COMPARE)
    update = dict(UPDATE, proposed={"b": 18, "c": 12.3, "d": 12.2})
    first = review(tmp_path, update)
    assert first["conclusions"]["effective"]["winner"] is None
    second = review(tmp_path, dict(UPDATE, measurement_id="b", observed=7, proposed={"c": 14, "d": 15}), 2)
    assert second["conclusions"]["effective"]["winner"] == "b"


def test_definition_cannot_be_rewritten_in_a_revision(tmp_path, reviewer):
    directory = start(tmp_path, THRESHOLD)
    for change in ({"boundary": 51}, {"unit": "min"}, {"proposed": {"d": 10}}, {"observed": -1}):
        with pytest.raises(ValueError):
            review(tmp_path, dict(UPDATE, **change))
    with pytest.raises(ValueError, match="prior"):
        review(tmp_path, number=2)
    (tmp_path / "research-factory.toml").write_text(GOAL + THRESHOLD.replace("12", "13"))
    with pytest.raises(ValueError, match="changed"):
        review(tmp_path)
    assert not (directory / "round-0001" / "review.json").exists()
    reviewer.assert_not_called()


@pytest.mark.parametrize("invalid", [
    {"boundary": 1}, {"upper": -1}, {"decision": {"kind": "threshold", "boundary": 5}},
    {"decision": {"kind": "compare", "alternatives": ["a", "a"], "direction": "minimize", "rationale": "x"}},
])
def test_ambiguous_goals_rejected(invalid):
    with pytest.raises(ValueError):
        ScientificGoal(target="Response", unit="s", criterion="Estimate error", lower=0, **invalid)


def test_replay_detects_changes_to_prior_review(tmp_path, reviewer):
    directory = start(tmp_path, COMPARE)
    saved = review(tmp_path)
    saved["effective"][0]["value"] = 17
    (directory / "round-0001" / "review.json").write_text(json.dumps(saved))
    with pytest.raises(ValueError, match="review"):
        review(tmp_path, dict(UPDATE, measurement_id="b", proposed={"c": 14, "d": 15}), 2)
    reviewer.assert_called_once()


def test_design_reads_goal_before_any_agent(tmp_path):
    config = tmp_path / "research-factory.toml"
    request = ResearchRequest(question="How fast is onset?", context="", constraints=[])
    config.write_text(GOAL.replace("Time to onset", "TODO"))
    with patch("research_factory.planning.invoke_role") as intake:
        with pytest.raises(ValueError, match="scientific goal"):
            draft_design(request, ["simulation"], 3, tmp_path)
        intake.assert_not_called()
        config.write_text(GOAL + COMPARE)
        intake.side_effect = RuntimeError("stop after intake")
        draft_design(request, ["simulation"], 3, tmp_path)
        supplied = intake.call_args.args[1]["constraints"]
        assert json.loads(supplied[0].split(": ", 1)[1]) == goal_context(tmp_path)["scientific_goal"]

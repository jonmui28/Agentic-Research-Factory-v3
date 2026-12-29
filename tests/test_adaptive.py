from dataclasses import replace

import pytest

from research_factory.adaptive import AdaptiveStudy
from research_factory.verification import PairedCheck
from research_factory.model_roles import load_role


def study():
    return AdaptiveStudy("Improve transfer", "Higher gain wins", "control", ("a", "b"), 2,
                         lambda row: row["gain"])


def answer(choice):
    return dict(choice=choice, diagnosis="low agreement", competing_explanation="noise",
                previous_prediction_check="compare to control", prediction="higher gain",
                rationale="alter weights", falsifier="lower gain", uncertainty="single split")


def test_adaptive_feedback_and_tie():
    assert load_role("adaptive_planner").metadata.id == "adaptive_planner"
    packets = []

    def plan(role, packet, trace):
        assert role == "adaptive_planner" and trace["historical"]
        packets.append(packet)
        return answer(next(iter(packet["available"]), "stop"))

    result = study().run(lambda i, key: {"gain": [0., .4, .4][i]}, plan)
    assert result["selected"] == "a"
    assert packets[1]["available"] == ["b"]
    assert packets[1]["history"][1]["proposal"] == answer("a")
    assert packets[1]["history"][1]["validation"] == {"gain": .4}
    assert packets[2]["remaining"] == 0 and packets[2]["available"] == []
    assert len(packets[0]["history"]) == 1


@pytest.mark.parametrize("action", ["control", "a", "stop", "unregistered"])
def test_invalid_choice_never_measured(action):
    measured = []

    def measure(i, name):
        measured.append(name)
        return {"gain": 1.}

    with pytest.raises(ValueError, match="previously measured"):
        study().run(measure, lambda role, data, trace: answer("a" if data["remaining"] == 2 else action))
    assert measured == ["control", "a"]


def test_invalid_metrics():
    with pytest.raises(ValueError, match="finite"):
        study().run(lambda i, name: {"gain": float("nan")})


@pytest.mark.parametrize("role", ["adaptive_planner", "results_analyst", "results_analysis_reviewer"])
def test_upgraded_roles(role):
    meta = load_role(role).metadata
    assert meta.model == "gpt-6.3-astra"
    assert meta.reasoning_effort == "high"


def test_confirmation_spends_round_and_preserves_selection():
    tested = []
    pairs = []
    packets = []
    actions = iter(("a", "verify 1 0", "b", "stop"))

    def plan(role, packet, trace):
        packets.append(packet)
        return answer(next(actions))

    def measure(step, key):
        tested.append((step, key))
        return {"gain": {"control": 0., "a": .5, "b": .4}[key]}

    def confirm(step, first, second):
        pairs.append((step, first, second))
        return PairedCheck(first, second, ((4., 1.), (2., 2.)))

    protocol = replace(study(), rounds=3, confirmation=confirm, panel_units=2)
    result = protocol.run(measure, plan)
    assert tested == [(0, "control"), (1, "a"), (3, "b")]
    assert pairs == [(2, "a", "control")]
    assert packets[0]["available"] == ["a", "b"]
    assert "verify 1 0" in packets[1]["available"]
    assert packets[2]["remaining"] == 1
    assert packets[2]["available"] == ["b"]
    check = packets[2]["history"][-1]
    assert "score" not in check
    assert check["verification"]["changed"] == 1
    assert check["verification"]["mean_delta"] == 1.5
    assert result["selected"] == "a"


@pytest.mark.parametrize("choice", ["verify 1 1", "verify 1 2", "verify 0 1"])
def test_bad_or_reused_comparison_is_never_run(choice):
    pairs = []

    def confirm(step, first, second):
        pairs.append(step)
        return PairedCheck(first, second, ((.5, 1.),))

    actions = iter(("a", "verify 1 0", choice))
    protocol = replace(study(), rounds=3, confirmation=confirm, panel_units=1)
    with pytest.raises(ValueError, match="previously measured"):
        protocol.run(lambda i, d: {"gain": .1}, lambda *args: answer(next(actions)))
    assert pairs == [2]


@pytest.mark.parametrize("pairs", [(), ((1., float("nan")),), ((.1, .5), (.4, .6))])
def test_reject_inconsistent_panel(pairs):
    actions = iter(("a", "verify 1 0", "stop"))
    protocol = replace(study(), panel_units=1, confirmation=lambda i, a, b: PairedCheck(a, b, pairs))
    with pytest.raises(ValueError, match="confirmation units|Non-finite"):
        protocol.run(lambda *args: {"gain": .1}, lambda *args: answer(next(actions)))


def test_single_unit_uncertainty_unknown():
    assert PairedCheck("one", "two", ((.4, .3),)).summary()["standard_error"] is None

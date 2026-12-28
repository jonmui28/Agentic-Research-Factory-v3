import pytest

from research_factory.adaptive import AdaptiveStudy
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

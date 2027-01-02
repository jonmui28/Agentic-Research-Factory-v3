from copy import deepcopy

from research_factory.adaptive import AdaptiveStudy
from research_factory.experiment_contrast import CONTRAST_PROTOCOL
from research_factory.live_validation import LiveValidation
from research_factory.role_contracts import AdaptiveDecision


def test_followup_changes_design_instructions_only():
    state = LiveValidation(confirm=True)
    args = ("yield", "Use MAE.", {"features": 2}, 4)
    initial = state.request(*args)
    assert CONTRAST_PROTOCOL not in initial["protocol"]
    state.observe({"proposal": "control"}, {"loss": 100}, 91)
    state.observe({"proposal": "candidate"}, {"loss": 99.9}, 94)
    before = state.history()
    old = state.request(*args, compare_explanations=False)
    new = state.request(*args)
    assert new.pop("protocol") == old.pop("protocol") + "\n" + CONTRAST_PROTOCOL
    assert new == old
    assert new["history"][-1]["confirmation"]["supported"] is False
    assert new["incumbent"] == "0"
    assert state.history() == before
    # Mutating the returned packet cannot revise a previous prediction.
    new["history"][1]["validation"]["loss"] = -1
    assert state.history() == before


def test_open_history_keeps_forecasts_and_closes_without_an_extra_design():
    state = LiveValidation(confirm=False)
    args = ("strength", "Measure MAE.", {"features": 1}, 3)
    state.observe({}, {"loss": 2}, 987654)
    design = {"forecast": "A: MAE below 1.5. B: MAE above 2.1. Otherwise unresolved."}
    state.observe(design, {"loss": 1.8}, 987654)
    design["forecast"] = "rewritten"
    packet = state.request(*args)
    assert packet["protocol"].count(CONTRAST_PROTOCOL) == 1
    assert "1.5" in packet["history"][-1]["design"]["forecast"]
    assert "987654" not in str(packet)
    state.observe({}, {"loss": 2.3}, 987654)
    closed = state.request(*args)
    assert closed["available"] == []
    assert "both original predictions" in closed["protocol"]
    assert CONTRAST_PROTOCOL not in closed["protocol"]
    assert closed["incumbent"] == "1"


def test_catalog_planner_sees_same_protocol_and_fixed_ranking():
    packets = []

    def decide(role, packet, trace):
        packets.append(deepcopy(packet))
        answer = {key: "measurement" for key in AdaptiveDecision.model_fields}
        answer["choice"] = "variant" if packet["remaining"] else "stop"
        return answer

    study = AdaptiveStudy("goal", "Test gain", "baseline", ("variant",), 1, lambda obs: obs["gain"])
    result = study.run(lambda step, name: {"gain": 1 - step}, decide)
    assert CONTRAST_PROTOCOL in packets[0]["protocol"]
    assert "both original predictions" in packets[1]["protocol"]
    assert packets[1]["available"] == []
    assert result["selected"] == "baseline"

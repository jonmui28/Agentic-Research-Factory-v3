import pytest

from research_factory.live_validation import LiveValidation


def test_panel_reaches_next_design_but_only_for_small_gains():
    live = LiveValidation(confirm=True)
    live.observe({"idea": "first"}, {"loss": 100}, 23)
    live.observe({"idea": "second"}, {"loss": 99}, 23)
    request = live.request("goal", "fixed", {"features": 2}, 4)
    assert request["incumbent"] == "0"
    assert request["remaining"] == 2
    assert "confirmation" not in request["history"][1]
    assert request["history"][2]["confirmation"] == dict(
        candidate_step=1, control_step=0, candidate_loss=23, control_loss=23, supported=False
    )
    request["history"][1]["validation"]["loss"] = 0
    # A rejected challenger never becomes the reference for the next comparison.
    accepted = live.observe({}, {"loss": 99.5}, 22)
    assert accepted["confirmation"]["control_step"] == 0
    assert live.incumbent == 2
    assert "confirmation" not in live.observe({}, {"loss": 90}, 30)
    assert live.incumbent == 3
    assert live.request("goal", "fixed", {}, 4)["available"] == []


def test_control_does_not_disclose_or_use_panel():
    control = LiveValidation(confirm=False)
    for loss in (10, 9.99, 9.99, 11):
        control.observe({}, {"loss": loss}, 987654)
    assert control.incumbent == 1
    assert "987654" not in str(control.history())
    assert all("confirmation" not in row for row in control.history())


@pytest.mark.parametrize("invalid", [None, float("inf"), float("nan"), -1, True])
def test_invalid_observation_cannot_advance_history(invalid):
    run = LiveValidation(confirm=True)
    with pytest.raises(ValueError):
        run.observe({}, {"loss": 1}, invalid)
    with pytest.raises(ValueError):
        run.observe({}, {"loss": invalid}, 1)
    assert run.history() == []
    assert run.incumbent is None

import numpy as np
import pytest

from research_factory.disagreement import disagreement_report


def test_pair_with_ties_and_opposite_subgroup_directions():
    result = disagreement_report(
        [2, 2, 3, 4], [1, 1, 3, 0], [2, 0, 5, 1],
        slices={"high_spread": [False, False, True, True]}, minimum=2,
    )
    panel = result["panel"]
    assert panel["control_mae"] == 1.5
    assert panel["candidate_mae"] == 1.75
    assert panel["delta_mae"] == 0.25
    assert (panel["better"], panel["worse"], panel["tied"]) == (2, 2, 0)
    split = result["comparisons"]["high_spread"]
    assert split["in_group"]["delta_mae"] == 0.5
    assert split["other"]["delta_mae"] == 0.0
    assert split["in_group"]["mean_prediction_change"] == 1.5


def test_equal_losses_count_as_ties_even_when_predictions_differ():
    summary = disagreement_report([1, 1], [0, 0], [2, 2], slices={}, minimum=2)
    assert summary["panel"]["tied"] == 2
    assert summary["panel"]["mean_prediction_change"] == 2


def test_suppress_rare_group_and_its_reconstructable_complement():
    report = disagreement_report(
        np.arange(20), np.arange(20), np.ones(20),
        slices={"small": np.arange(20) < 9, "large": np.arange(20) >= 9},
    )
    for group in report["comparisons"].values():
        assert group == {"status": "too few cases"}


@pytest.mark.parametrize("bad", [[1], [0, np.inf], [np.nan, 1], [[1], [2]]])
def test_incompatible_predictions_are_rejected(bad):
    with pytest.raises(ValueError):
        disagreement_report([0, 1], [1, 1], bad, slices={}, minimum=2)


@pytest.mark.parametrize("bad", [[True], [0, 1], [True, None], [[False], [True]]])
def test_split_requires_an_aligned_boolean_mask(bad):
    with pytest.raises(ValueError):
        disagreement_report([1, 1], [1, 1], [1, 1], slices={"slice": bad}, minimum=2)

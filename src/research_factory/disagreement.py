"""Aggregate paired regression errors on a reserved development panel."""

from collections.abc import Mapping

import numpy as np
from numpy.typing import ArrayLike


def _vector(values: ArrayLike, size: int, name: str) -> np.ndarray:
    data = np.asarray(values, dtype=float)
    if data.shape != (size,) or not np.isfinite(data).all():
        raise ValueError(f"{name} must supply one finite value per panel case")
    return data


def disagreement_report(
    observed: ArrayLike,
    control: ArrayLike,
    candidate: ArrayLike,
    *,
    slices: Mapping[str, ArrayLike],
    minimum: int = 10,
) -> dict:
    """Summarize aligned absolute errors. Each boolean split compares True to False.

    Define splits from inputs or predictions before inspecting outcomes. Both
    groups must reach the minimum. Never include final-test observations.
    """
    y = np.asarray(observed, dtype=float)
    if type(minimum) is not int or minimum < 2 or y.ndim != 1 or len(y) < minimum:
        raise ValueError("Insufficient panel rows or invalid minimum group size")
    y = _vector(y, len(y), "observed")
    baseline = _vector(control, len(y), "control")
    challenger = _vector(candidate, len(y), "candidate")
    baseline_error = np.abs(baseline - y)
    challenger_error = np.abs(challenger - y)
    difference = challenger_error - baseline_error
    if not np.isfinite(difference).all():
        raise ValueError("Non-finite loss difference")

    def summarize(mask):
        delta = difference[mask]
        return dict(
            n=len(delta),
            control_mae=float(baseline_error[mask].mean()),
            candidate_mae=float(challenger_error[mask].mean()),
            delta_mae=float(delta.mean()),
            mean_prediction_change=float(np.abs(challenger[mask] - baseline[mask]).mean()),
            better=int((delta < 0).sum()),
            worse=int((delta > 0).sum()),
            tied=int((delta == 0).sum()),
        )

    contrasts = {}
    for name, values in slices.items():
        mask = np.asarray(values)
        if not isinstance(name, str) or not name.strip() or mask.dtype.kind != "b" or mask.shape != y.shape:
            raise ValueError("Each named split requires a boolean vector aligned with the panel")
        if min(mask.sum(), (~mask).sum()) < minimum:
            contrasts[name] = {"status": "too few cases"}
        else:
            contrasts[name] = {"in_group": summarize(mask), "other": summarize(~mask)}

    return dict(
        metric="MAE, candidate minus control. Positive means the candidate did worse.",
        panel=summarize(np.ones(len(y), dtype=bool)),
        comparisons=contrasts,
        interpretation=(
            "Exploratory comparisons on one reused development panel. Groups can overlap. "
            "A concentration of errors suggests a hypothesis, not a cause. "
            "Use primary folds to test a competing explanation and specify a refuting result."
        ),
    )

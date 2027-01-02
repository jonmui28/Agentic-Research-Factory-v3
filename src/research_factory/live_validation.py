"""Round-by-round model selection with optional secondary development feedback."""

from copy import deepcopy
from decimal import Decimal
from math import isfinite

from .condition_audit import review_measurement
from .experiment_contrast import experiment_protocol
from .role_contracts import AdaptiveRequest


def _loss(value: float) -> Decimal:
    if type(value) not in (int, float) or not isfinite(value) or value < 0:
        raise ValueError("Expected a finite, nonnegative development loss")
    return Decimal(str(value))


class LiveValidation:
    """Minimize a named primary loss. Keep panel scores outside the role history."""

    def __init__(self, *, confirm: bool, metric: str = "loss", margin: float = 0.01):
        if not metric or _loss(margin) > 1:
            raise ValueError("Specify a metric and a relative margin between zero and one")
        self.metric = metric
        self.confirm = confirm
        self.margin = _loss(margin)
        self._rows = []
        self._panel = {}
        self.incumbent = None

    def history(self) -> list[dict]:
        """Return only evidence released for this trajectory, including failed trials."""
        return deepcopy(self._rows)

    def request(
        self, goal: str, protocol: str, initial: dict, budget: int, *, compare_explanations: bool = True
    ) -> dict:
        """Assemble the next open-design input or a closing review after the final fit."""
        remaining = budget - len(self._rows)
        if budget < 1 or remaining < 0:
            raise ValueError("Invalid fit budget")
        selection = (
            f"For relative reductions up to {100 * self.margin}% inclusive, promotion also "
            "requires lower loss on the same reserved development panel. Review any "
            "confirmation before planning. Reusing this panel makes it adaptive evidence. "
            "Investigate disagreement and explain uncertainty."
            if self.confirm else "Every strict reduction in primary loss becomes the incumbent."
        )
        instructions = f"{protocol}\n{selection}"
        if compare_explanations:
            instructions = experiment_protocol(instructions, measured=bool(self._rows), remaining=remaining)
        return AdaptiveRequest(
            goal=goal, protocol=instructions, remaining=remaining,
            incumbent="none" if self.incumbent is None else str(self.incumbent),
            history=[deepcopy(initial), *self.history()],
            available=["experiment"] if remaining else [],
        ).model_dump(mode="json")

    def observe(self, design: dict, validation: dict, panel_loss: float | None = None) -> dict:
        """Record a fit and decide before the next proposal. Step numbers start at zero."""
        step = len(self._rows)
        if self.metric not in validation:
            raise ValueError(f"Missing primary metric: {self.metric}")
        loss = _loss(validation[self.metric])
        if self.confirm:
            _loss(panel_loss)
        prior = self.incumbent
        selected = step if prior is None else prior
        row = dict(step=step, design=deepcopy(design), validation=deepcopy(validation),
                   proposal=deepcopy(design.get("proposal")))
        if prior is not None:
            previous = _loss(self._rows[prior]["validation"][self.metric])
            if loss < previous:
                selected = step
                if self.confirm and previous - loss <= previous * self.margin:
                    control = self._panel[prior]
                    supported = panel_loss < control
                    row["confirmation"] = dict(
                        candidate_step=step, control_step=prior, candidate_loss=panel_loss,
                        control_loss=control, supported=supported,
                    )
                    if not supported:
                        selected = prior
        row["incumbent"] = str(selected)
        review_measurement([*self._rows, row])
        if self.confirm:
            self._panel[step] = panel_loss
        self._rows.append(row)
        self.incumbent = selected
        return deepcopy(row)

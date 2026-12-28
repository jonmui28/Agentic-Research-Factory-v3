"""Freeze candidate orders before release and record the evidence used at each batch boundary."""

import hashlib
import json
import math
import operator
from pathlib import Path

from pydantic import Field

from .role_contracts import Contract, ForecastText, Review, ScientificGoal, SelectionDesign
from .scientific_goal import goal_constraints

OPERATORS = {"lt": operator.lt, "le": operator.le, "gt": operator.gt, "ge": operator.ge}


def selection_input(context: dict) -> dict:
    goal = context.get("scientific_goal")
    if goal is not None:
        parsed = ScientificGoal.model_validate(goal)
        if parsed.selection is not None:
            return {"scientific_goal": parsed.model_dump(exclude_none=True)}
    return {}


def validate_selection(goal: ScientificGoal, design: dict) -> SelectionDesign:
    objective = goal.selection
    if objective is None:
        raise ValueError("Define scientific_goal.selection before making choices.")
    plan = SelectionDesign.model_validate(design)
    if plan.primary_metric != objective.metric or plan.measurement_budget != objective.budget:
        raise ValueError("The primary metric and budget must match the scientific goal.")
    rule = plan.selection_plan
    if rule.first_method != rule.frozen_method:
        raise ValueError("Freeze the same rule used for the initial selection.")
    if not plan.controls or any(not item.strip() for item in plan.controls):
        raise ValueError("Describe at least one matched baseline control.")
    if rule.first_method == rule.alternate_method:
        raise ValueError("Specify a different action when the evidence contradicts the plan.")
    if not {rule.first_method, rule.alternate_method} <= set(plan.methods):
        raise ValueError("Include both acquisition methods in methods.")
    return plan


class SelectionRecord(Contract):
    goal: ScientificGoal
    design: SelectionDesign
    eligible: list[ForecastText] = Field(min_length=1)
    frozen_order: list[ForecastText] = Field(min_length=1)

    @classmethod
    def from_review(cls, record: dict, eligible: list[str], frozen_order: list[str]) -> "SelectionRecord":
        """Bind the candidate pool to the actual problem definition seen by both roles."""
        from .planning import review_status

        review = Review.model_validate(record["review"])
        if record["status"] != "ready_for_review" or review_status(review.model_dump()) != "ready_for_review":
            raise ValueError("The selection design needs a completed plan review.")
        if not record.get("scientific_goal"):
            raise ValueError("Missing scientific goal in design record.")
        goal = ScientificGoal.model_validate(record["scientific_goal"])
        expected = goal_constraints({"scientific_goal": record["scientific_goal"]})
        if not set(expected) <= set(record["request"]["constraints"]):
            raise ValueError("Problem definition differs from the intake request.")
        design = validate_selection(goal, record["design"])
        turns = record.get("iterations", [])
        if not turns or turns[-1]["design"] != record["design"] or turns[-1]["review"] != record["review"]:
            raise ValueError("Design differs from the last reviewed iteration.")
        if record.get("available_methods") and not set(design.methods) <= set(record["available_methods"]):
            raise ValueError("Use only the available measurement methods.")
        item = cls(goal=goal, design=design, eligible=eligible, frozen_order=frozen_order)
        item.check()
        return item

    def check(self) -> None:
        validate_selection(self.goal, self.design.model_dump())
        if len(set(self.eligible)) != len(self.eligible):
            raise ValueError("Candidate IDs must be unique.")
        if len(self.frozen_order) != self.design.measurement_budget:
            raise ValueError("Freeze the full query budget.")
        if (len(set(self.frozen_order)) != len(self.frozen_order)
                or not set(self.frozen_order) <= set(self.eligible)):
            raise ValueError("The frozen order must contain distinct eligible IDs.")

    def fingerprint(self):
        return hashlib.sha256(json.dumps(self.model_dump(mode="json"), sort_keys=True,
                                         allow_nan=False).encode()).hexdigest()

    def freeze(self, path: Path) -> str:
        """An identical retry is safe. Reject a replacement even after partial work."""
        self.check()
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(self.model_dump_json(indent=2) + "\n")
        except FileExistsError:
            if self != type(self).model_validate_json(path.read_bytes()):
                raise ValueError("The study already has a different frozen plan.") from None
        return self.fingerprint()

    def choose(self, observed_ids: list[str], signal: float | None, digest: str) -> dict:
        self.check()
        if digest != self.fingerprint():
            raise ValueError("Study definition or baseline changed after freezing.")
        if len(set(observed_ids)) != len(observed_ids) or not set(observed_ids) <= set(self.eligible):
            raise ValueError("Outcomes must correspond to distinct eligible IDs.")
        remaining = self.design.measurement_budget - len(observed_ids)
        if remaining < 0:
            raise ValueError("Selection budget exceeded.")
        if (observed_ids and signal is None) or (not observed_ids and signal is not None):
            raise ValueError("Provide a measured diagnostic only after a release.")
        if signal is not None and (type(signal) not in (int, float) or not math.isfinite(signal)):
            raise ValueError("Evidence must be a finite number.")
        rule = self.design.selection_plan
        switch = signal is not None and OPERATORS[rule.operator](signal, rule.threshold)
        method = rule.alternate_method if switch else rule.first_method
        return dict(measured=len(observed_ids), remaining=remaining, signal=signal,
                    triggered=switch, method=method if remaining else None,
                    frozen_digest=digest)

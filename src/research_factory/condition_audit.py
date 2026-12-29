"""Check predictions against development measurements, independently of the ranking."""

from decimal import Decimal
from math import isfinite
from operator import eq, ge, gt, le, lt

from .role_contracts import AdaptiveDecision, EvidenceDecision, PredictionCondition


_COMPARISONS = {"<": lt, "<=": le, ">": gt, ">=": ge, "==": eq}


def evaluate_conditions(conditions: list[dict], observed: dict, prior: dict[int, dict]) -> dict:
    """Evaluate the original thresholds on the reported scale. Never impute missing data."""
    checks = []
    for raw in conditions:
        rule = PredictionCondition.model_validate(raw)
        value = observed.get(rule.metric)
        reference = None
        if rule.reference_step is not None:
            reference = prior.get(rule.reference_step, {}).get(rule.metric)
        status = "unmeasured"
        difference = None
        if value is not None and (rule.reference_step is None or reference is not None):
            for number in (value, reference) if reference is not None else (value,):
                if type(number) not in (int, float) or not isfinite(number):
                    raise ValueError("Expected a finite numeric observation")
            # Respect decimal cutoffs even when subtracting two binary floats.
            tested = Decimal(str(value))
            if reference is not None:
                tested -= Decimal(str(reference))
                difference = str(tested)
            passed = _COMPARISONS[rule.comparison](tested, Decimal(str(rule.threshold)))
            status = "met" if passed else "missed"
        checks.append(dict(**rule.model_dump(mode="json"), observed=value, reference=reference,
                           difference=difference, status=status))

    # Conjunction within a direction. A failed support test alone never supports a rival.
    satisfied = []
    for purpose in ("support", "challenge"):
        group = [c for c in checks if c["purpose"] == purpose]
        if group and all(c["status"] == "met" for c in group):
            satisfied.append(purpose)
    outcome = satisfied[0] if len(satisfied) == 1 else "unresolved"
    if any(c["status"] == "unmeasured" for c in checks):
        outcome = "unresolved"
    return {"checks": checks, "criterion_outcome": outcome}


def review_measurement(history: list[dict]) -> None:
    """Expose the previous prediction check before choosing the next experiment."""
    latest = history[-1]
    proposal = latest["proposal"]
    if not proposal or "conditions" not in proposal:
        return
    prior = {row["step"]: row["validation"] for row in history[:-1] if "validation" in row}
    observed = latest.get("validation", latest.get("verification", {}))
    latest["condition_audit"] = evaluate_conditions(proposal["conditions"], observed, prior)


def record_decision(answer: dict, history: list[dict]) -> dict:
    """Bind the interpretation to the measured trial and validate the next commitment."""
    # Archived v1 callbacks can still run their original protocol.
    if isinstance(answer, AdaptiveDecision):
        answer = answer.model_dump(mode="json")
    fields = {"conditions", "fit_rationale", "scientific_conclusion"}
    if isinstance(answer, dict) and fields.isdisjoint(answer):
        if "condition_audit" in history[-1]:
            raise ValueError("A registered trial requires an interpretation")
        return AdaptiveDecision.model_validate(answer).model_dump(mode="json")

    decision = EvidenceDecision.model_validate(answer)
    for condition in decision.conditions:
        ref = condition.reference_step
        if ref is not None and (ref >= len(history) or "validation" not in history[ref]):
            raise ValueError("Reference an existing development measurement")
    latest = history[-1]
    latest["fit_decision"] = {"selected": latest["incumbent"], "rationale": decision.fit_rationale}
    latest["scientific_conclusion"] = decision.scientific_conclusion
    return decision.model_dump(mode="json")

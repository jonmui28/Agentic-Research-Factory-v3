"""Evaluate explicit arithmetic recipes against a frozen evidence snapshot."""

import hashlib
import json
import math
import operator
from fractions import Fraction
from pathlib import Path
from typing import Literal

from pydantic import Field

from .role_contracts import Contract, Evidence


CONTEXT_KEY = "checked_calculations"


class EvidenceField(Contract):
    evidence_id: str = Field(min_length=1)
    path: list[str | int] = Field(max_length=24)


class CalculationRef(Contract):
    calculation_id: str = Field(min_length=1)


class Recipe(Contract):
    id: str = Field(pattern=r"^[a-zA-Z][a-zA-Z0-9_-]{0,79}$")
    operation: Literal["count", "sum", "mean", "mean_absolute", "min", "max", "difference", "ratio",
                       "percent", "abs", "lt", "lte", "gt", "gte", "eq"]
    inputs: list[EvidenceField | CalculationRef] = Field(min_length=1, max_length=2000)
    unit: str = Field(min_length=1, max_length=60)


class CalculationPlan(Contract):
    schema_version: Literal[1]
    recipes: list[Recipe] = Field(min_length=1, max_length=128)


def read_calculation_plan(path: Path) -> CalculationPlan:
    return CalculationPlan.model_validate_json(path.read_text(encoding="utf-8-sig"))


def calculation_digest(artifact: dict | list) -> str:
    return hashlib.sha256(json.dumps(artifact, sort_keys=True, allow_nan=False).encode("utf-8")).hexdigest()


def _field(details: object, ref: EvidenceField) -> object:
    value = details
    for part in ref.path:
        if isinstance(value, dict) and isinstance(part, str) and part in value:
            value = value[part]
        elif isinstance(value, list) and isinstance(part, int) and 0 <= part < len(value):
            value = value[part]
        else:
            raise ValueError(f"Missing field {ref.path!r} in evidence {ref.evidence_id!r}.")
    return value


def _number(value: object) -> Fraction:
    if isinstance(value, Fraction):
        return value
    if type(value) not in (int, float):
        raise ValueError("Numeric calculations require numeric evidence fields and prior results.")
    return Fraction(str(value))


def _calculate(op: str, values: list[Fraction]) -> Fraction | bool:
    if op == "sum":
        return sum(values, Fraction())
    if op == "mean":
        return sum(values, Fraction()) / len(values)
    if op == "mean_absolute":
        return sum(map(abs, values), Fraction()) / len(values)
    if op in ("min", "max"):
        return (min if op == "min" else max)(values)
    if op == "abs":
        if len(values) != 1:
            raise ValueError("abs requires one input.")
        return abs(values[0])
    if len(values) != 2:
        raise ValueError(f"{op} requires two inputs in operand order.")
    a, b = values
    if op == "difference":
        return a - b
    if op in ("ratio", "percent"):
        if not b:
            raise ValueError("A ratio cannot have a zero denominator.")
        return a / b * (100 if op == "percent" else 1)
    comparisons = {"lt": operator.lt, "lte": operator.le, "gt": operator.gt,
                   "gte": operator.ge, "eq": operator.eq}
    return comparisons[op](a, b)


def _display_value(value: Fraction | bool) -> int | float | bool:
    if isinstance(value, bool):
        return value
    if value.denominator == 1:
        return value.numerator
    display = float(value)
    if not math.isfinite(display) or (not display and value):
        raise ValueError("The result is outside the JSON display range.")
    return display


def evaluate_calculations(snapshot: Evidence, plan: CalculationPlan, evidence_digest: str) -> dict:
    evidence = {item.id: item.details for item in snapshot.evidence}
    computed: dict[str, tuple[Fraction | bool, list[str]]] = {}
    results = []
    for recipe in plan.recipes:
        try:
            if recipe.id in computed:
                raise ValueError("Calculation IDs must be unique.")
            values = []
            sources = []
            for ref in recipe.inputs:
                if isinstance(ref, EvidenceField):
                    if ref.evidence_id not in evidence:
                        raise ValueError(f"Unknown evidence ID {ref.evidence_id!r}.")
                    values.append(_field(evidence[ref.evidence_id], ref))
                    sources.append(ref.evidence_id)
                else:
                    if ref.calculation_id not in computed:
                        raise ValueError(f"Unknown or forward calculation reference {ref.calculation_id!r}.")
                    value, ids = computed[ref.calculation_id]
                    values.append(value)
                    sources.extend(ids)
            evidence_ids = list(dict.fromkeys(sources))
            if recipe.operation == "count":
                if len(evidence_ids) != len(values) or any(
                    not isinstance(ref, EvidenceField) or ref.path for ref in recipe.inputs
                ):
                    raise ValueError("count requires distinct whole evidence records.")
                value = Fraction(len(values))
            else:
                value = _calculate(recipe.operation, [_number(v) for v in values])
            display = _display_value(value)
        except (ValueError, OverflowError) as error:
            raise ValueError(f"Calculation {recipe.id!r}: {error}") from error
        computed[recipe.id] = (value, evidence_ids)
        results.append({
            **recipe.model_dump(mode="json"), "value": display, "evidence_ids": evidence_ids,
            "exact": str(value) if isinstance(value, Fraction) else None,
        })
    return {"schema_version": 1, "evidence_sha256": evidence_digest, "results": results}

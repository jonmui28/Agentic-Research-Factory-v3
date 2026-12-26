"""Compare recomputed controls with numeric fields in the accepted evidence."""

import math

from pydantic import Field

from .quantitative_checks import EvidenceField, _field
from .role_contracts import Contract


class BaselineCheck(Contract):
    key: str = Field(min_length=1, max_length=100)
    source: EvidenceField
    abs_tol: float = Field(default=0, ge=0)
    rel_tol: float = Field(default=0, ge=0, lt=1)


def resolve_checks(raw, snapshot):
    if not isinstance(raw, list) or not 1 <= len(raw) <= 32:
        raise ValueError("Specify between one and 32 baseline checks.")
    checks = [BaselineCheck.model_validate(item) for item in raw]
    if len({check.key for check in checks}) != len(checks):
        raise ValueError("Baseline check keys must be unique.")
    evidence = {item.id: item.details for item in snapshot.evidence}
    resolved = []
    for check in checks:
        ref = check.source
        if ref.evidence_id not in evidence:
            raise ValueError(f"Unknown baseline evidence {ref.evidence_id!r}.")
        expected = _field(evidence[ref.evidence_id], ref)
        if not is_number(expected):
            raise ValueError(f"Baseline check {check.key!r} must reference a finite number.")
        resolved.append({**check.model_dump(mode="json"), "expected": expected})
    return resolved


def is_number(value):
    return type(value) is int or (type(value) is float and math.isfinite(value))


def compare_checks(checks, actual):
    controls = actual if isinstance(actual, dict) else {}
    results = []
    for check in checks:
        value = controls.get(check["key"])
        passed = False
        if is_number(value):
            try:
                passed = value == check["expected"] or (
                    (check["abs_tol"] or check["rel_tol"]) and math.isclose(
                        value, check["expected"], abs_tol=check["abs_tol"], rel_tol=check["rel_tol"]))
            except OverflowError:
                passed = False
        results.append({**check, "actual": value if is_number(value) else None, "passed": bool(passed)})
    return {"status": "passed" if all(row["passed"] for row in results) else "failed", "checks": results}

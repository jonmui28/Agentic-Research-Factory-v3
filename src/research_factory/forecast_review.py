"""Gate changes to quantitative forecasts using only released observations."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import mean

from . import model_roles
from .role_contracts import ForecastPacket, ForecastReview, ForecastReviewInput


def comparisons(packet: ForecastPacket) -> ForecastReviewInput:
    if packet.lower >= packet.upper or not packet.lower < packet.boundary < packet.upper:
        raise ValueError("Use an interior decision boundary and increasing bounds.")
    ids = set()
    residuals = defaultdict(list)
    for row in [*packet.measurements, *packet.pending]:
        if row.id in ids:
            raise ValueError("Duplicate or already measured forecast target.")
        ids.add(row.id)
        for key in ("original", "observed", "previous", "proposed"):
            if hasattr(row, key) and not packet.lower <= getattr(row, key) <= packet.upper:
                raise ValueError(f"{row.id}: {key} is outside the declared range.")
    evidence = packet.measurements
    for m in evidence:
        residuals[m.group].append(m.observed - m.original)
    offsets = {group: mean(errors) for group, errors in residuals.items()}
    deltas = []
    for row in packet.pending:
        shift = offsets.get(row.group, 0.0)
        simple = min(packet.upper, max(packet.lower, row.original + shift))
        deltas.append({
            "id": row.id, "correction": simple, "mean_residual": shift,
            "shift_from_previous": row.proposed - row.previous,
            "shift_from_original": row.proposed - row.original,
            "gap_to_correction": row.proposed - simple,
            "changes_winner": (row.previous >= packet.boundary) != (row.proposed >= packet.boundary),
        })
    return ForecastReviewInput(packet=packet, comparisons=deltas)


def review_revision(packet: ForecastPacket, output: Path) -> dict:
    """Freeze the proposal and audit before writing the only effective forecast."""
    brief = comparisons(packet)
    payload = brief.model_dump(mode="json")
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    path = output / "review.json"
    replay = path.exists()
    if replay:
        record = json.loads(path.read_bytes())
        if record["input"] != payload or record["sha256"] != fingerprint:
            raise ValueError("This review directory already belongs to another revision.")
        answer = record["review"]
    else:
        trace = {"historical": True}
        answer = model_roles.invoke_role("forecast_reviewer", payload, trace)
        record = {"sha256": fingerprint, "input": payload, "review": answer, "trace": trace}

    checked = ForecastReview.model_validate(answer)
    decisions = {c.id: c for c in checked.assessments}
    if len(decisions) != len(checked.assessments) or set(decisions) != {r.id for r in packet.pending}:
        raise ValueError("Review every pending forecast exactly once.")
    known = {m.id: m for m in packet.measurements}
    effective = []
    for row, delta in zip(packet.pending, brief.comparisons, strict=True):
        choice = decisions[row.id]
        if not set(choice.measurement_ids) <= known.keys():
            raise ValueError("A forecast review cited an unknown measurement.")
        accepted = choice.decision == "adopt"
        reason = None
        if accepted and row.proposed != row.previous:
            support = {known[i].condition for i in choice.measurement_ids if known[i].group == row.group}
            if not support:
                raise ValueError("A revision needs evidence from the same declared comparison group.")
            if packet.measurements[-1].id not in choice.measurement_ids:
                raise ValueError("A revision must address the newest measurement.")
            if delta.changes_winner and not choice.boundary_justification.strip():
                raise ValueError("A changed winner needs a justification for crossing the boundary.")
            if delta.changes_winner and len(support) < 2:
                # A single residual cannot establish how the response varies between conditions.
                reason = "Crossing is provisional until a second distinct same-group condition supports it."
                accepted = False
        effective.append({"id": row.id, "decision": "adopt" if accepted else "retain",
                          "value": row.proposed if accepted else row.previous, "guard": reason})
    if replay and record["effective"] != effective:
        raise ValueError("Saved forecast does not match its review. Use a new review directory.")
    record["effective"] = effective
    if not replay:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
    return record


def command(args):
    packet = ForecastPacket.model_validate_json(args.packet.read_bytes())
    record = review_revision(packet, args.output_dir)
    print(json.dumps({"review": str(args.output_dir / "review.json"), "effective": record["effective"]}, indent=2))
    return 0


def add_parser(commands):
    forecast = commands.add_parser("forecast", help="Review predictions before revealing the next measurement.")
    review = forecast.add_subparsers(dest="forecast_action", required=True).add_parser("review")
    review.add_argument("--packet", type=Path, required=True, help="Frozen numeric forecasts and past measurements.")
    review.add_argument("--output-dir", type=Path, required=True, help="One directory per revision.")
    review.set_defaults(handler=command)

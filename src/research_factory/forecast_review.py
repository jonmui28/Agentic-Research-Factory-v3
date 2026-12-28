"""Gate changes to quantitative forecasts using only released observations."""

from __future__ import annotations

import argparse
import hashlib
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from statistics import mean

from . import model_roles
from .role_contracts import (
    Compare, ForecastPacket, ForecastReview, ForecastReviewInput, PendingRow, StudyPacket, Threshold,
)


def within_tolerance(left: float, right: float, tolerance: float) -> bool:
    # Preserve exact decimal ties at the declared measurement resolution.
    return abs(Decimal(str(left)) - Decimal(str(right))) <= Decimal(str(tolerance))


def conclusions(packet: StudyPacket, values: dict[str, float]) -> dict[str, str | None]:
    rule = packet.goal.decision
    if rule is None:
        return {}
    if isinstance(rule, Threshold):
        labels = {}
        for key, value in values.items():
            if within_tolerance(value, rule.boundary, rule.tolerance):
                labels[key] = None if rule.tie == "unresolved" else rule.tie
            else:
                labels[key] = "above" if value > rule.boundary else "below"
        return labels

    # Compare every declared alternative, including any already observed.
    scores = {m.id: m.observed for m in packet.measurements}
    scores.update(values)
    best = (min if rule.direction == "minimize" else max)(scores[i] for i in rule.alternatives)
    tied = [i for i in rule.alternatives if within_tolerance(scores[i], best, rule.tolerance)]
    return {"winner": tied[0] if len(tied) == 1 else None}


def projected(packet: StudyPacket) -> dict:
    return {key: conclusions(packet, {row.id: getattr(row, key) for row in packet.pending})
            for key in ("previous", "proposed")}


def affects_decision(packet: StudyPacket, labels: dict, row: PendingRow) -> bool:
    if isinstance(packet.goal.decision, Compare):
        # Even a partial adoption can change the leader.
        return row.id in packet.goal.decision.alternatives and row.previous != row.proposed
    return labels["previous"].get(row.id) != labels["proposed"].get(row.id)


def reviewed_conclusions(brief: ForecastReviewInput, effective: list[dict], support: dict) -> dict:
    packet = brief.packet
    rule = packet.goal.decision
    if rule is None:
        return {}
    labels = conclusions(packet, {item["id"]: item["value"] for item in effective})
    if rule.min_conditions:
        for key in labels:
            relevant = rule.alternatives if isinstance(rule, Compare) else [key]
            if any(support[i] < rule.min_conditions for i in relevant if i in support):
                labels[key] = None
    return {**brief.conclusions, "effective": labels}


def comparisons(packet: ForecastPacket | StudyPacket) -> ForecastReviewInput:
    study = isinstance(packet, StudyPacket)
    scale = packet.goal if study else packet
    labels = projected(packet) if study else None
    if not study and not packet.lower < packet.boundary < packet.upper:
        raise ValueError("Use an interior decision boundary and increasing bounds.")
    ids = set()
    residuals = defaultdict(list)
    for row in [*packet.measurements, *packet.pending]:
        if row.id in ids:
            raise ValueError("Duplicate or already measured forecast target.")
        ids.add(row.id)
        for key in ("original", "observed", "previous", "proposed"):
            if not hasattr(row, key):
                continue
            value = getattr(row, key)
            if (scale.lower is not None and value < scale.lower) or (scale.upper is not None and value > scale.upper):
                raise ValueError(f"{row.id}: {key} is outside the declared range.")
    evidence = packet.measurements
    for m in evidence:
        residuals[m.group].append(m.observed - m.original)
    offsets = {group: mean(errors) for group, errors in residuals.items()}
    deltas = []
    for row in packet.pending:
        shift = offsets.get(row.group, 0.0)
        simple = row.original + shift
        if scale.lower is not None:
            simple = max(scale.lower, simple)
        if scale.upper is not None:
            simple = min(scale.upper, simple)
        deltas.append({
            "id": row.id, "correction": simple, "mean_residual": shift,
            "shift_from_previous": row.proposed - row.previous,
            "shift_from_original": row.proposed - row.original,
            "gap_to_correction": row.proposed - simple,
            "changes_winner": (affects_decision(packet, labels, row) if study else
                               (row.previous >= packet.boundary) != (row.proposed >= packet.boundary)),
        })
    return ForecastReviewInput(packet=packet, comparisons=deltas, conclusions=labels)


def review_revision(packet: ForecastPacket | StudyPacket, output: Path, *, replay_only: bool = False) -> dict:
    """Freeze the proposal and audit before writing the only effective forecast."""
    brief = comparisons(packet)
    legacy = isinstance(packet, ForecastPacket)
    payload = brief.model_dump(mode="json", exclude_none=legacy)
    fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True, allow_nan=False).encode()).hexdigest()
    output.mkdir(parents=True, exist_ok=True)
    path = output / "review.json"
    replay = path.exists()
    if replay_only and not replay:
        raise ValueError("A prior review is missing.")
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
    cited_conditions = {}
    for row, delta in zip(packet.pending, brief.comparisons, strict=True):
        choice = decisions[row.id]
        if not set(choice.measurement_ids) <= known.keys():
            raise ValueError("A forecast review cited an unknown measurement.")
        accepted = choice.decision == "adopt"
        reason = None
        support = {known[i].condition for i in choice.measurement_ids if known[i].group == row.group}
        cited_conditions[row.id] = len(support)
        if accepted and row.proposed != row.previous:
            if not support:
                raise ValueError("A revision needs evidence from the same declared comparison group.")
            if packet.measurements[-1].id not in choice.measurement_ids:
                raise ValueError("A revision must address the newest measurement.")
            if not legacy and delta.changes_winner and not choice.boundary_justification.strip():
                raise ValueError("Explain how this change affects the problem-defined decision.")
            if legacy and delta.changes_winner and not choice.boundary_justification.strip():
                raise ValueError("A changed winner needs a justification for crossing the boundary.")
            # Preserve the historical gate only for archived v1 packets.
            if legacy and delta.changes_winner and len(support) < 2:
                # A single residual cannot establish how the response varies between conditions.
                reason = "Crossing is provisional until a second distinct same-group condition supports it."
                accepted = False
        effective.append({"id": row.id, "decision": "adopt" if accepted else "retain",
                          "value": row.proposed if accepted else row.previous, "guard": reason})
    if replay and record["effective"] != effective:
        raise ValueError("Saved forecast does not match its review. Use a new review directory.")
    record["effective"] = effective
    if not legacy:
        labels = reviewed_conclusions(brief, effective, cited_conditions)
        if replay and record.get("conclusions") != labels:
            raise ValueError("Saved conclusion differs from the problem definition and review.")
        record["conclusions"] = labels
    if not replay:
        with path.open("x", encoding="utf-8") as stream:
            json.dump(record, stream, ensure_ascii=False, indent=2, allow_nan=False)
            stream.write("\n")
    return record


def command(args):
    from .scientific_goal import goal_context

    if args.study:
        if args.output_dir or not args.round:
            raise ValueError("Supply --round with --study. The study manages its output directory.")
        from .forecast_study import review_round
        output, record = review_round(args.project_dir, args.study, args.round, args.packet)
    else:
        if not args.output_dir or args.round is not None or goal_context(args.project_dir):
            raise ValueError("Use forecast start and review --study for a problem-defined goal.")
        packet = ForecastPacket.model_validate_json(args.packet.read_bytes())
        output = args.output_dir
        record = review_revision(packet, output)
    summary = {"review": str(output / "review.json"), "effective": record["effective"]}
    if "conclusions" in record:
        summary["conclusions"] = record["conclusions"]
    print(json.dumps(summary, indent=2))
    return 0


def add_parser(commands):
    from .forecast_study import start

    forecast = commands.add_parser("forecast", help="Review predictions before revealing the next measurement.")
    actions = forecast.add_subparsers(dest="forecast_action", required=True)
    begin = actions.add_parser("start", help="Freeze the problem goal and original predictions.")
    begin.add_argument("--grid", type=Path, required=True)
    begin.set_defaults(handler=start)
    review = actions.add_parser("review")
    for action in (begin, review):
        action.add_argument("--project-dir", type=Path, default=Path.cwd())
        action.add_argument("--study", required=action is begin, help="Study name under runs/forecasts.")
    review.add_argument("--round", type=int, help="Study revision number, starting at 1.")
    review.add_argument("--packet", type=Path, required=True, help="Released measurement and proposed values.")
    review.add_argument("--output-dir", type=Path, help="Legacy self-contained packets only.")
    review.set_defaults(handler=command)

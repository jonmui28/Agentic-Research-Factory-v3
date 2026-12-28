"""Lock a problem and forecast grid before accepting sequential observations."""

import hashlib
import json
import re
from pathlib import Path

from pydantic import Field

from .role_contracts import (
    Compare, Contract, ForecastRow, ForecastText, ObservedRow, PendingRow, ScientificGoal, StudyPacket,
)
from .scientific_goal import project_config, project_goal


class Grid(Contract):
    rows: list[ForecastRow] = Field(min_length=2)


class Update(Contract):
    measurement_id: ForecastText
    observed: float
    proposed: dict[str, float]
    rationale: ForecastText


def _directory(root: Path, study: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]{0,63}", study):
        raise ValueError("Use letters, digits, dashes and underscores for the study name.")
    return root / "runs" / "forecasts" / study


def _snapshot(root: Path, grid: Grid) -> dict:
    config = project_config(root)
    goal = project_goal(config)
    if goal is None:
        raise ValueError("Define [scientific_goal] in research-factory.toml before forecast start.")
    project = config["project"]
    ids = {row.id for row in grid.rows}
    if len(ids) != len(grid.rows) or any(not goal.contains(row.original) for row in grid.rows):
        raise ValueError("Each grid row needs a unique ID and an original forecast in range.")
    if isinstance(goal.decision, Compare) and not set(goal.decision.alternatives) <= ids:
        raise ValueError("Each declared alternative must have a forecast row.")
    definition = {"experiment_id": project["experiment_id"], "goal": goal.model_dump(exclude_none=True),
                  "grid": grid.model_dump()}
    digest = hashlib.sha256(json.dumps(definition, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return {"definition": definition, "sha256": digest}


def start(args):
    snapshot = _snapshot(args.project_dir, Grid.model_validate_json(args.grid.read_bytes()))
    directory = _directory(args.project_dir, args.study)
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "start.json"
    path.write_text(json.dumps(snapshot, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"start": str(path), "sha256": snapshot["sha256"]}))
    return 0


def review_round(root: Path, study: str, number: int, path: Path) -> tuple[Path, dict]:
    from .forecast_review import review_revision

    directory = _directory(root, study)
    frozen = json.loads((directory / "start.json").read_bytes())
    grid = Grid.model_validate(frozen["definition"]["grid"])
    if frozen != _snapshot(root, grid):
        raise ValueError("The project or scientific goal changed. Start a new study.")
    if not 1 <= number < len(grid.rows):
        raise ValueError("A revision needs one new observation and at least one pending forecast.")
    goal = ScientificGoal.model_validate(frozen["definition"]["goal"])
    pending = {row.id: row for row in grid.rows}
    previous = {row.id: row.original for row in grid.rows}
    measurements = []
    # Rebuild prior packets from the frozen grid and released observations.
    # Revalidate saved decisions locally, without re-running earlier agents.
    for turn in range(1, number + 1):
        output = directory / f"round-{turn:04d}"
        if turn == number:
            update = Update.model_validate_json(path.read_bytes())
        else:
            saved = output / "review.json"
            if not saved.is_file():
                raise ValueError(f"Missing prior review for round {turn}.")
            prior = StudyPacket.model_validate(json.loads(saved.read_bytes())["input"]["packet"])
            latest = prior.measurements[-1]
            update = Update(measurement_id=latest.id, observed=latest.observed,
                            proposed={r.id: r.proposed for r in prior.pending}, rationale=prior.rationale)
        row = pending.pop(update.measurement_id, None)
        if row is None or update.proposed.keys() != pending.keys():
            raise ValueError("Reveal one new grid ID and supply every remaining forecast exactly once.")
        measurements.append(ObservedRow(**row.model_dump(), observed=update.observed))
        packet = StudyPacket(goal=goal, measurements=measurements, rationale=update.rationale, pending=[
            PendingRow(**r.model_dump(), previous=previous[r.id], proposed=update.proposed[r.id])
            for r in pending.values()
        ])
        record = review_revision(packet, output, replay_only=turn < number)
        previous = {item["id"]: item["value"] for item in record["effective"]}
    return output, record

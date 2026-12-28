"""Read the problem author's scientific definition before design or execution."""

import tomllib
from pathlib import Path

from .role_contracts import ScientificGoal


def project_config(root: Path) -> dict:
    path = root / "research-factory.toml"
    return tomllib.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def project_goal(config: dict) -> ScientificGoal | None:
    if "scientific_goal" not in config:
        return None  # Older problems predate structured goals.
    return ScientificGoal.model_validate(config["scientific_goal"])


def goal_context(root: Path) -> dict:
    goal = project_goal(project_config(root))
    return {"scientific_goal": goal.model_dump(exclude_none=True)} if goal else {}


def goal_constraints(context: dict) -> list[str]:
    if "scientific_goal" not in context:
        return []
    goal = ScientificGoal.model_validate(context["scientific_goal"])
    return ["Problem-defined scientific goal: " + goal.model_dump_json(exclude_none=True)]

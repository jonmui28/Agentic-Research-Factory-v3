"""Project boundary and versioned on-disk workflow requests."""
import hashlib
import json
import re
from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator

from .role_contracts import Contract, ForecastText, ResearchRequest
from .capability_contracts import Analysis, Claim, Contrast, Requirement

MODES = {
    "fixed": r"fixed|predefined|predetermined|benchmark",
    "adaptive": r"adaptiv|optimi[sz]|sequential search|maximi[sz]|minimi[sz]",
    "evidence": r"evidence|literature|publications?|papers?|published studies|systematic review",
    "observational": r"observational|longitudinal|paired|cohort data",
    "simulation": r"simulat|statistical power|power analysis",
    "replication": r"replicat|reproduc|recomput",
}


def encode(value):
    return json.dumps(value, allow_nan=False, sort_keys=True, ensure_ascii=False, indent=2).encode()


def digest(value):
    return hashlib.sha256(encode(value)).hexdigest()


def inside(root, name):
    root = root.resolve(strict=True)
    path = Path(name)
    if path.anchor or ".." in path.parts or ":" in str(path):
        raise ValueError("Expected a project-relative path.")
    result = (root / path).resolve()
    if not result.is_relative_to(root) or result == root:
        raise ValueError("Reference escapes the project.")
    return result


def write_new(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        stream.write(encode(data))


class Stage(Contract):
    mode: str
    source: ForecastText
    after: list[str] = Field(default_factory=list)
    # Require an earlier coverage decision before releasing dependent work.
    requires_direct: str | None = None
    optional: bool = False
    reason: str = ""
    cost: int = Field(default=1, ge=1)
    skill_version: int = Field(default=1, ge=1)
    target: str | None = None
    comparison_filter: str | None = None
    route_steps: list[int] = Field(default_factory=list)
    claims: list[Claim] = Field(default_factory=list, max_length=100)


class Project(Contract):
    schema_version: Literal[1]
    question: ForecastText
    goal: ForecastText
    author: ForecastText
    revision: ForecastText
    protocol: Literal["exploratory", "confirmatory"] = "exploratory"
    amends: str | None = Field(default=None, pattern="^[0-9a-f]{64}$")
    amendment_reason: ForecastText | None = None
    hypotheses: list[ForecastText] = Field(default_factory=list)
    context: str = ""
    constraints: list[ForecastText] = Field(default_factory=list)
    references: list[ForecastText] = Field(default_factory=list)
    approved_code: list[ForecastText] = Field(default_factory=list)
    decisions_needed: list[ForecastText] = Field(default_factory=list)
    allow: list[Literal["screen", "statistics", "campaign", "tracking", "remote", "network", "model", "retrieval"]] = Field(default_factory=list)
    restricted: bool = True
    budget: int = Field(default=1, ge=0)
    stages: list[Stage] = Field(default_factory=list, max_length=8)
    requirements: list[Requirement] = Field(default_factory=list, max_length=20)
    contrasts: list[Contrast] = Field(default_factory=list, max_length=5)
    inputs: dict[str, str] = Field(default_factory=dict)
    plan: str | None = None
    required_skills: list[str] = Field(default_factory=list)
    skill_rounds: int = Field(default=0, ge=0, le=4)
    examples: str | None = None
    analysis: Analysis | None = None
    share_input_layouts: bool = False

    @model_validator(mode="after")
    def validate_scope(self):
        if bool(self.amends) != bool(self.amendment_reason):
            raise ValueError("Specify the prior digest and amendment reason together.")
        if self.restricted and set(self.allow) & {"network", "remote", "model", "retrieval"}:
            raise ValueError("Restricted inputs cannot leave the project.")
        if self.requirements and self.stages:
            raise ValueError("Use either structured requirements or explicit stages.")
        return self

    def route(self, root=None):
        if self.stages:
            return self.stages
        text = f"{self.question} {self.goal}".lower()
        modes = [k for k, pattern in MODES.items() if re.search(pattern, text)]
        if ("adaptive" in modes and "fixed" in modes and "benchmark" in text
                and not re.search(r"fixed|predefined|predetermined", text)):
            modes.remove("fixed")
        if root is not None and not set(modes).intersection({"fixed", "adaptive"}):
            from .question_routing import check_scope, infer
            if len(modes) != 1 or modes[0] not in self.inputs or self.examples or len(self.inputs) > 1:
                return infer(root, self, text, modes)
            # A mode-named input is a binding, not consent to a different objective.
            check_scope(text)
        if len(modes) != 1:
            raise ValueError(f"Clarify the comparison and choose explicit stages. Candidate modes {modes}.")
        mode, = modes
        if mode not in self.inputs:
            raise ValueError(f"Supply inputs.{mode} for the proposed {mode} workflow.")
        return [Stage(mode=mode, source=self.inputs[mode], cost=max(1, self.budget) if mode in ("fixed", "adaptive") else 1,
                      reason=f"Matched {mode} to the requested decision.")]


def scaffold(root, request, author):
    root.mkdir(parents=True, exist_ok=True)
    spec = Project(schema_version=1, author=author, revision="draft-1", question=request.question,
                   goal=request.question, context=request.context, constraints=request.constraints,
                   decisions_needed=["Confirm the comparison, inputs, permissions and budget."])
    write_new(inside(root, "research.json"), spec.model_dump())


def load(root):
    return Project.model_validate_json(inside(root, "research.json").read_bytes())


def request_for_planning(root):
    project = load(root)
    context = [project.context, project.goal, *project.hypotheses]
    context.extend(inside(root, name).read_text(encoding="utf-8") for name in project.references)
    return ResearchRequest(question=project.question, context="\n".join(context),
                           constraints=project.constraints + project.decisions_needed)

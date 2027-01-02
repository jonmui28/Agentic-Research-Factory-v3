"""Versioned contracts for structured planning and bounded executable skills."""
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


Text = Annotated[str, Field(min_length=1, max_length=500)]
Scale = Literal["share", "total"]
Instruction = Literal["population", "sample", "positive", "lower", "upper", "sum", "mul", "div"]
Expression = Annotated[list[Instruction], Field(min_length=1, max_length=16)]


class Program(Strict):
    point: Expression
    low: Expression
    high: Expression


class Development(Strict):
    estimand: Scale
    failures: list[Text]
    previous: Program | None


class Stratum(Strict):
    group: Text
    stratum: Text
    population: int = Field(ge=1, le=1_000_000)
    sample: int = Field(ge=1, le=500)
    positive: int = Field(ge=0)

    @model_validator(mode="after")
    def valid(self):
        if not self.positive <= self.sample <= self.population:
            raise ValueError("Require positives <= sample <= population.")
        return self


class Survey(Strict):
    estimand: Scale
    first: Text
    second: Text
    sampling: Literal["uniform_without_replacement"]
    rows: list[Stratum] = Field(min_length=2, max_length=40)

    @model_validator(mode="after")
    def partitions(self):
        if self.first == self.second or {r.group for r in self.rows} != {self.first, self.second}:
            raise ValueError("Identify two distinct observed groups.")
        if len({(r.group, r.stratum) for r in self.rows}) != len(self.rows):
            raise ValueError("Duplicate stratum within group.")
        return self

    def groups(self):
        return [[r.model_dump(exclude={"group", "stratum"}) for r in self.rows if r.group == g]
                for g in (self.first, self.second)]


class Estimate(Strict):
    point: float
    low: float
    high: float


class Requirement(Strict):
    objective: Text
    capability: Text
    input_key: str | None
    expected_output: Text
    verification: Text
    route_steps: list[int]
    needs: Literal["procedure", "evidence", "decision", "permission", "infeasible", "protocol"]


class Rival(Strict):
    explanation: Text
    prediction: Text


class Contrast(Strict):
    decision: Text
    rivals: list[Rival] = Field(min_length=2, max_length=6)
    arms: list[Text] = Field(min_length=2, max_length=6)
    controls: list[Text] = Field(min_length=1)
    varies: list[Text] = Field(min_length=1)
    change_rule: Text
    unresolved: Text


class CompilerInput(Strict):
    question: str
    goal: str
    context: str
    constraints: list[str]
    available_inputs: list[str]
    supported: list[str]
    route: list[str]


class Equation(Strict):
    label: Text
    expression: Text


class Formula(Strict):
    kind: Literal["formula"]
    paths: list[Text] = Field(min_length=1, max_length=32)
    equations: list[Equation] = Field(min_length=1, max_length=8)


class Allocation(Strict):
    kind: Literal["allocation"]
    weights: Text
    costs: Text
    budget: Text
    minimum: int = Field(ge=1, le=1000)
    maximum: int = Field(ge=1, le=1000)
    term: Text


class Spectrum(Strict):
    kind: Literal["spectrum"]
    series: Text
    shortest: float = Field(ge=2)
    longest: float = Field(gt=2)


class Location(Strict):
    label: Text
    x: float
    y: float


class Spatial(Strict):
    kind: Literal["spatial"]
    observations: Text
    predict: list[Location] = Field(min_length=1, max_length=64)
    threshold: float


class Citation(Strict):
    identifier: Text
    date: Text
    locator: Text
    quote: Text
    relation: Literal["supports", "context", "dependent"]
    cites: list[Text]


class SourceAudit(Strict):
    kind: Literal["sources"]
    citations: list[Citation] = Field(min_length=2, max_length=24)
    gaps: list[Text] = Field(min_length=1, max_length=12)


Analysis = Formula | Allocation | Spectrum | Spatial | SourceAudit


class FormulaTask(Strict):
    variables: int
    expressions: list[str]
    previous: list[str]
    failures: list[str]


class FormulaProgram(Strict):
    postfix: list[Text] = Field(min_length=1, max_length=8)


class Blueprint(Strict):
    requirements: list[Requirement] = Field(min_length=1, max_length=20)
    contrasts: list[Contrast] = Field(max_length=5)
    survey: Survey | None
    assumptions: list[Text]
    analysis: Analysis | None

    @model_validator(mode="before")
    @classmethod
    def legacy(cls, value):
        if isinstance(value, dict) and "analysis" not in value:
            return dict(value, analysis=None)
        return value


class Claim(Strict):
    field: list[str | int] = Field(min_length=1, max_length=12)
    value: float
    tolerance: float = Field(default=1e-9, ge=0, le=0.001)

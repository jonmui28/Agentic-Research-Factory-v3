"""Versioned data exchanged by the research roles."""

from typing import Annotated, Literal
from urllib.parse import urlsplit

from pydantic import model_validator, BaseModel, ConfigDict, Field, JsonValue, StringConstraints, field_validator

from .capability_contracts import Blueprint, CompilerInput, Development, FormulaProgram, FormulaTask, Program


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)


class ResearchRequest(Contract):
    question: str
    context: str
    constraints: list[str]


class ResearchBrief(Contract):
    question: str
    hypotheses: list[str]
    constraints: list[str]
    open_questions: list[str]


class LiteratureRequest(Contract):
    queries: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=400)]] = Field(
        min_length=1, max_length=5,
    )


class LiteratureDocument(Contract):
    url: str = Field(min_length=1, max_length=1500)
    title: str = Field(min_length=1, max_length=350)
    text: str = Field(min_length=1, max_length=12000)


MAX_DOCUMENTS = 8


class GroundedLiteratureRequest(LiteratureRequest):
    documents: list[LiteratureDocument] | None = Field(default=None, min_length=1, max_length=MAX_DOCUMENTS)


class LiteratureSource(Contract):
    id: str = Field(pattern=r"^L[1-9][0-9]*$")
    title: str = Field(min_length=1, max_length=350)
    url: str = Field(min_length=1, max_length=1500)
    access: Literal["abstract", "full_text"]
    finding: str = Field(min_length=1, max_length=800)
    applicability: str = Field(min_length=1, max_length=800)

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        url = urlsplit(value)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or any(character.isspace() or character in "<>" for character in value)):
            raise ValueError("A literature source must have a public HTTPS citation URL.")
        return value


class LiteratureReview(Contract):
    sources: list[LiteratureSource] = Field(max_length=6)
    limitations: list[str] = Field(max_length=6)

    @field_validator("sources")
    @classmethod
    def unique_sources(cls, sources: list[LiteratureSource]) -> list[LiteratureSource]:
        if len({source.id for source in sources}) != len(sources):
            raise ValueError("Literature source IDs must be unique.")
        if len({source.url for source in sources}) != len(sources):
            raise ValueError("Literature source URLs must be unique.")
        return sources


class DraftDesign(Contract):
    methods: list[str]
    controls: list[str]
    primary_metric: str
    measurement_budget: int
    stopping_rule: str


class Review(Contract):
    verdict: Literal["ready", "revise"]
    findings: list[str]
    requested_changes: list[str]
    unresolved_questions: list[str]


class DesignRevision(Contract):
    previous_design: DraftDesign
    previous_review: Review


class DesignInput(Contract):
    brief: ResearchBrief
    available_methods: list[str]
    revision: DesignRevision | None


class ReviewInput(Contract):
    brief: ResearchBrief
    design: DraftDesign
    previous_review: Review | None


class LiteratureDesignInput(DesignInput):
    literature: LiteratureReview | None = None


class LiteratureDesignReviewInput(ReviewInput):
    literature: LiteratureReview | None = None


class Source(Contract):
    path: str
    sha256: str
    content: str


class MeasurementDirections(Contract):
    sources: list[Source]


class MeasurementDraft(Contract):
    script: str
    rationale: str
    assumptions: list[str]


class EvidenceItem(Contract):
    id: str = Field(min_length=1)
    kind: Literal["initial", "measurement", "comparison", "diagnostic"]
    details: dict[str, JsonValue]


class CandidateAction(Contract):
    id: str = Field(min_length=1)
    description: str = Field(min_length=1)
    measurement_cost: int = Field(gt=0)
    parameters: dict[str, JsonValue]


class Evidence(Contract):
    schema_version: Literal[1]
    source: Literal["campaign", "replay"]
    question: str = Field(min_length=1)
    remaining_measurements: int = Field(ge=0)
    context: dict[str, JsonValue]
    evidence: list[EvidenceItem]
    actions: list[CandidateAction]


class Finding(Contract):
    claim: str
    evidence_ids: list[str]


class AnalysisFinding(Contract):
    claim: str = Field(min_length=1)
    claim_type: Literal["observation", "interpretation"]
    evidence_ids: list[str] = Field(min_length=1)


class Analysis(Contract):
    evidence_sufficiency: Literal["insufficient", "incomplete", "conflicting", "adequate"]
    findings: list[AnalysisFinding]
    uncertainties: list[str]
    competing_explanations: list[str]


class ConditionCheck(Contract):
    condition: str = Field(min_length=1)
    status: Literal["met", "missed", "unmeasured"]
    evidence: str = Field(min_length=1)
    evidence_ids: list[str] = Field(min_length=1)


class ResultsAnalysis(Analysis):
    condition_checks: list[ConditionCheck]
    fit_decision: AnalysisFinding | None
    scientific_conclusion: AnalysisFinding | None


class AnalysisIssue(Contract):
    category: Literal["unsupported_claim", "missing_comparison", "overstated_causality",
                      "unreported_uncertainty", "incorrect_calculation", "other"]
    severity: Literal["major", "minor"]
    explanation: str = Field(min_length=1)
    evidence_ids: list[str]


class AnalysisReviewInput(Contract):
    snapshot: Evidence
    analysis: ResultsAnalysis | Analysis


class AnalysisReview(Contract):
    verdict: Literal["accept", "revise"]
    issues: list[AnalysisIssue]
    requested_changes: list[str]
    unresolved_questions: list[str]


ForecastText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


class DecisionRule(Contract):
    rationale: ForecastText
    tolerance: float = Field(default=0, ge=0)
    min_conditions: int | None = Field(default=None, ge=1)


class Threshold(DecisionRule):
    kind: Literal["threshold"]
    boundary: float
    tie: Literal["above", "below", "unresolved"]


class Compare(DecisionRule):
    kind: Literal["compare"]
    alternatives: list[ForecastText] = Field(min_length=2)
    direction: Literal["minimize", "maximize"]

    @field_validator("alternatives")
    @classmethod
    def distinct(cls, values):
        if len(set(values)) != len(values):
            raise ValueError("Supply distinct comparison alternatives.")
        return values


class SelectionGoal(Contract):
    metric: ForecastText
    direction: Literal["minimize", "maximize"]
    population: ForecastText
    budget: int = Field(gt=0)

    @field_validator("population", "metric")
    @classmethod
    def defined(cls, value):
        if value.upper().startswith("TODO"):
            raise ValueError("Define the selection population and metric before design.")
        return value


class ScientificGoal(Contract):
    selection: SelectionGoal | None = None
    target: ForecastText
    unit: ForecastText
    criterion: ForecastText
    lower: float | None = None
    upper: float | None = None
    decision: Threshold | Compare | None = None

    @field_validator("target", "unit", "criterion")
    @classmethod
    def filled(cls, value):
        if value.upper().startswith("TODO"):
            raise ValueError("Fill in the scientific goal before starting the problem.")
        return value

    @model_validator(mode="after")
    def check_range(self):
        if self.lower is not None and self.upper is not None and self.lower >= self.upper:
            raise ValueError("Scientific goal bounds must increase.")
        if isinstance(self.decision, Threshold):
            boundary = self.decision.boundary
            if ((self.lower is not None and boundary <= self.lower)
                    or (self.upper is not None and boundary >= self.upper)):
                raise ValueError("The decision boundary must lie inside the scientific range.")
        return self

    def contains(self, value: float) -> bool:
        return (self.lower is None or value >= self.lower) and (self.upper is None or value <= self.upper)


class SelectionPlan(Contract):
    goal_link: ForecastText
    alternative_goal: ForecastText
    first_method: ForecastText
    frozen_method: ForecastText
    freeze_procedure: ForecastText
    comparison: ForecastText
    assumption: ForecastText
    evidence: ForecastText
    operator: Literal["lt", "le", "gt", "ge"]
    threshold: float
    alternate_method: ForecastText
    reversal_reason: ForecastText


class SelectionDesign(DraftDesign):
    selection_plan: SelectionPlan


class SelectionRevision(DesignRevision):
    previous_design: SelectionDesign


class SelectionInput(LiteratureDesignInput):
    scientific_goal: ScientificGoal
    revision: SelectionRevision | None


class SelectionReviewInput(LiteratureDesignReviewInput):
    scientific_goal: ScientificGoal
    design: SelectionDesign


class ForecastRow(Contract):
    id: ForecastText
    group: ForecastText
    condition: ForecastText
    original: float


class ObservedRow(ForecastRow):
    observed: float


class PendingRow(ForecastRow):
    previous: float
    proposed: float


class ForecastPacket(Contract):
    question: ForecastText
    unit: ForecastText
    lower: float
    upper: float
    boundary: float
    rationale: ForecastText
    measurements: list[ObservedRow] = Field(min_length=1)
    pending: list[PendingRow] = Field(min_length=1)


class StudyPacket(Contract):
    goal: ScientificGoal
    rationale: ForecastText
    measurements: list[ObservedRow] = Field(min_length=1)
    pending: list[PendingRow] = Field(min_length=1)


class ForecastComparison(Contract):
    id: ForecastText
    correction: float
    mean_residual: float
    shift_from_previous: float
    shift_from_original: float
    gap_to_correction: float
    changes_winner: bool


class ForecastReviewInput(Contract):
    packet: ForecastPacket | StudyPacket
    comparisons: list[ForecastComparison]
    conclusions: dict[str, dict[str, str | None]] | None = None


class ForecastChallenge(Contract):
    id: ForecastText
    decision: Literal["adopt", "retain"]
    measurement_ids: list[ForecastText]
    comparison: ForecastText
    transfer_reason: ForecastText
    boundary_justification: str
    reversal_test: ForecastText


class ForecastReview(Contract):
    assessments: list[ForecastChallenge] = Field(min_length=1)


class RepairScope(Contract):
    measurement_id: str
    analyst_quote: str = Field(min_length=12)
    reviewer_quote: str = Field(min_length=12)
    defect: str = Field(min_length=12)
    correction: str = Field(min_length=12)
    independent_check: str = Field(min_length=12)
    withheld_claim: str = Field(min_length=12)


class RepairAssessment(Contract):
    reason: str = Field(min_length=1)
    repair: RepairScope | None


class AnalysisInput(Contract):
    snapshot: Evidence
    previous_analysis: ResultsAnalysis | Analysis | None
    previous_review: AnalysisReview | None


class MethodProposal(Contract):
    description: str
    measurement_cost: int


class Decision(Contract):
    action: Literal["propose", "ask", "stop"]
    candidate_id: str | None
    question: str | None
    rationale: str
    evidence_ids: list[str]
    expected_outcomes: list[str]
    method_proposal: MethodProposal | None


class CandidateTarget(Contract):
    candidate_id: str


class MethodTarget(Contract):
    method_proposal: MethodProposal


class ActionDetails(Contract):
    rationale: str
    evidence_ids: list[str]


class ProposeAction(ActionDetails):
    action: Literal["propose"]
    target: CandidateTarget | MethodTarget
    expected_outcomes: list[str]


class AskAction(ActionDetails):
    action: Literal["ask"]
    question: str


class StopAction(ActionDetails):
    action: Literal["stop"]


class ProposalResponse(Contract):
    # The role requires a JSON object at the root. Each nested action has only
    # the fields it can use.
    decision: ProposeAction | AskAction | StopAction

    def to_decision(self) -> Decision:
        action = self.decision
        proposal = action if isinstance(action, ProposeAction) else None
        target = proposal.target if proposal else None
        return Decision(
            action=action.action,
            candidate_id=target.candidate_id if isinstance(target, CandidateTarget) else None,
            question=action.question if isinstance(action, AskAction) else None,
            rationale=action.rationale,
            evidence_ids=action.evidence_ids,
            expected_outcomes=proposal.expected_outcomes if proposal else [],
            method_proposal=target.method_proposal if isinstance(target, MethodTarget) else None,
        )


class ProposalRevision(DesignRevision):
    previous_decision: Decision


class ProposalInput(Contract):
    snapshot: Evidence
    analysis: ResultsAnalysis | Analysis
    revision: ProposalRevision | None
    open_proposals: bool


class AcceptedAnalysisReview(AnalysisReview):
    verdict: Literal["accept"]


class ReviewedProposalInput(ProposalInput):
    analysis_review: AcceptedAnalysisReview


class ProjectSource(Contract):
    id: str
    path: str
    kind: Literal["context", "report", "summary"]
    excerpt: str


class ProjectTable(Contract):
    id: str
    path: str
    columns: list[str]
    example: dict[str, str]


class ProjectSummaryInput(Contract):
    project: str
    focus: str | None
    sources: list[ProjectSource]
    tables: list[ProjectTable]


class FigureFilter(Contract):
    column: str
    value: str


class ProjectFigure(Contract):
    title: str
    caption: str
    table_id: str
    kind: Literal["line", "bar", "scatter"]
    x: str
    y: list[str] = Field(min_length=1, max_length=6)
    x_label: str
    y_label: str
    group: str | None
    filters: list[FigureFilter]
    replicate: str | None
    interval: Literal["none", "t95"]
    evidence_ids: list[str]


class FigureRecipe(Contract):
    title: str
    instructions: str
    evidence_ids: list[str]


class ProjectSummaryOutput(Contract):
    overview: Finding
    milestones: list[Finding]
    findings: list[Finding]
    limitations: list[Finding]
    open_questions: list[Finding]
    figures: list[ProjectFigure]
    figure_recipes: list[FigureRecipe]


class ScientificCheckInput(Contract):
    design: DraftDesign
    review_findings: list[str]
    columns: list[str] = Field(min_length=1, max_length=32)
    data_description: str = Field(min_length=1, max_length=12_000)


class CheckRows(Contract):
    id: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]{0,59}$")
    rows: list[list[str]] = Field(min_length=1, max_length=50)


class CheckObservation(Contract):
    key: str = Field(min_length=1, max_length=100)
    value: int | float


class ProposedScientificCheck(CheckRows):
    purpose: str
    expected: list[CheckObservation] = Field(min_length=1, max_length=32)
    absent: list[str] = Field(max_length=32)


class ScientificCheckDraft(Contract):
    checks: list[ProposedScientificCheck] = Field(max_length=3)
    limitations: list[str]


class ScientificCalculationInput(ScientificCheckInput):
    fixtures: list[CheckRows] = Field(min_length=1, max_length=3)


class ScientificCalculation(Contract):
    id: str
    observations: list[CheckObservation] = Field(max_length=32)
    absent: list[str] = Field(max_length=32)
    reasoning: str


class ScientificCalculationOutput(Contract):
    results: list[ScientificCalculation] = Field(min_length=1, max_length=3)


class AdaptiveRequest(Contract):
    goal: str = Field(min_length=1)
    protocol: str = Field(min_length=1)
    remaining: int = Field(ge=0)
    incumbent: str = Field(min_length=1)
    history: list[dict[str, JsonValue]] = Field(min_length=1)
    available: list[str]


class AdaptiveDecision(Contract):
    diagnosis: str = Field(min_length=1)
    competing_explanation: str = Field(min_length=1)
    previous_prediction_check: str = Field(min_length=1)
    choice: str = Field(min_length=1)
    rationale: str = Field(min_length=1)
    prediction: str = Field(min_length=1)
    falsifier: str = Field(min_length=1)
    uncertainty: str = Field(min_length=1)



class PredictionCondition(Contract):
    """A threshold on a measurement, optionally relative to an earlier step."""

    metric: ForecastText
    reference_step: int | None = Field(ge=0)
    comparison: Literal["<", "<=", ">", ">=", "=="]
    threshold: float
    purpose: Literal["support", "challenge"]


class EvidenceDecision(AdaptiveDecision):
    conditions: list[PredictionCondition]
    fit_rationale: ForecastText
    scientific_conclusion: ForecastText

    @model_validator(mode="after")
    def check_registration(self):
        if self.choice == "stop" and self.conditions:
            raise ValueError("A closing review cannot register another test")
        if self.choice != "stop" and not self.conditions:
            raise ValueError("Register at least one condition before measurement")
        return self


class PlanningSkill(Contract):
    role: ForecastText
    capability: ForecastText


class PlanningContext(Contract):
    request: ResearchRequest
    goal: ForecastText
    available_methods: list[str]
    literature: LiteratureReview | None


class PlannerInput(PlanningContext):
    skills: list[PlanningSkill]
    follow_up_roles: list[PlanningSkill]


class Assignment(Contract):
    role: ForecastText
    rationale: ForecastText
    task: ForecastText


class ResearchPlan(Contract):
    objective: ForecastText
    assignments: list[Assignment]
    follow_up: list[Assignment]
    deferred: list[ForecastText]
    open_questions: list[ForecastText]
    next_step: ForecastText


class SpecialistInput(PlanningContext):
    assignment: Assignment


class SpecialistAdvice(Contract):
    recommendations: list[ForecastText] = Field(min_length=1, max_length=6)
    required_evidence: list[ForecastText]
    limitations: list[ForecastText]


class SkillProfile(PlanningSkill):
    role: str = Field(pattern=r"^local_[a-z][a-z0-9_]{1,47}$")
    capability: ForecastText = Field(max_length=240)
    procedure: list[ForecastText] = Field(min_length=1, max_length=5)
    verification: ForecastText


class Consultation(Contract):
    assignment: Assignment
    advice: SpecialistAdvice


class ResearchStep(Contract):
    task: ForecastText
    priority: Literal["essential", "helpful"]
    rationale: ForecastText
    capability: ForecastText
    prerequisites: list[int]


class ResearchRoute(Contract):
    steps: list[ResearchStep] = Field(min_length=1, max_length=10)

    @model_validator(mode="after")
    def validate_sequence(self):
        essential = set()
        for number, step in enumerate(self.steps, 1):
            parents = set(step.prerequisites)
            if len(parents) != len(step.prerequisites) or not parents <= set(range(1, number)):
                raise ValueError("Use distinct earlier step numbers for prerequisites.")
            if step.priority == "essential":
                if not parents <= essential:
                    raise ValueError("A prerequisite of essential work must itself be essential.")
                essential.add(number)
        if not essential:
            raise ValueError("Identify at least one essential research step.")
        return self


class WorkPackage(Contract):
    steps: list[int] = Field(min_length=1)
    owner: ForecastText
    inputs: list[ForecastText]
    procedure: ForecastText
    deliverable: ForecastText
    acceptance_test: ForecastText


class CapabilityCheck(Contract):
    criterion: int = Field(ge=1)
    outcome: Literal["covered", "skill_gap", "external_blocker"]
    basis: ForecastText
    action: ForecastText


class ProjectAssessment(Contract):
    work_packages: list[WorkPackage] = Field(min_length=1, max_length=10)
    checks: list[CapabilityCheck] = Field(min_length=1, max_length=8)


class TeamInput(PlannerInput):
    route: ResearchRoute
    profiles: list[SkillProfile]
    criteria: list[ForecastText]
    consultations: list[Consultation]
    previous_review: ProjectAssessment | None
    rounds_left: int


class TeamProposal(Contract):
    criteria: list[ForecastText] = Field(min_length=1, max_length=8)
    plan: ResearchPlan
    additions: list[SkillProfile] = Field(max_length=2)


class LocalConsultation(SpecialistInput):
    profile: SkillProfile


class ProjectAuditInput(PlanningContext):
    route: ResearchRoute
    profiles: list[SkillProfile]
    criteria: list[ForecastText]
    plan: ResearchPlan
    consultations: list[Consultation]
    previous_review: ProjectAssessment | None


SCHEMAS: dict[str, type[Contract]] = {
    "workflow-context.v1": CompilerInput,
    "workflow-blueprint.v1": Blueprint,
    "formula-task.v1": FormulaTask,
    "formula-program.v1": FormulaProgram,
    "development-input.v1": Development,
    "numerical-program.v1": Program,
    "research-context.v1": PlanningContext,
    "research-route.v1": ResearchRoute,
    "team-input.v2": TeamInput,
    "team-proposal.v1": TeamProposal,
    "local-consultation.v1": LocalConsultation,
    "project-audit-input.v2": ProjectAuditInput,
    "project-assessment.v2": ProjectAssessment,
    "planner-input.v1": PlannerInput,
    "research-plan.v1": ResearchPlan,
    "specialist-input.v1": SpecialistInput,
    "specialist-advice.v1": SpecialistAdvice,
    "adaptive-input.v1": AdaptiveRequest,
    "adaptive-decision.v1": AdaptiveDecision,
    "adaptive-decision.v2": EvidenceDecision,
    "research-request.v1": ResearchRequest,
    "research-brief.v1": ResearchBrief,
    "literature-request.v1": LiteratureRequest,
    "literature-request.v2": GroundedLiteratureRequest,
    "literature-review.v1": LiteratureReview,
    "design-input.v2": DesignInput,
    "design-input.v3": LiteratureDesignInput,
    "draft-design.v1": DraftDesign,
    "selection-input.v1": SelectionInput,
    "selection-design.v1": SelectionDesign,
    "selection-review-input.v1": SelectionReviewInput,
    "design-review-input.v2": ReviewInput,
    "design-review-input.v3": LiteratureDesignReviewInput,
    "design-review.v2": Review,
    "measurement-directions.v1": MeasurementDirections,
    "measurement-draft.v1": MeasurementDraft,
    "research-evidence.v1": Evidence,
    "research-analysis-input.v2": AnalysisInput,
    "research-analysis.v2": Analysis,
    "research-analysis.v3": ResultsAnalysis,
    "research-analysis-review-input.v1": AnalysisReviewInput,
    "research-analysis-review.v1": AnalysisReview,
    "forecast-review-input.v1": ForecastReviewInput,
    "forecast-review.v1": ForecastReview,
    "bounded-repair.v1": RepairAssessment,
    "proposal-input.v3": ProposalInput,
    "proposal-input.v4": ReviewedProposalInput,
    "experiment-proposal.v2": Decision,
    "experiment-proposal.v3": ProposalResponse,
    "project-summary-input.v1": ProjectSummaryInput,
    "project-summary-output.v1": ProjectSummaryOutput,
    "scientific-check-input.v1": ScientificCheckInput,
    "scientific-check-draft.v2": ScientificCheckDraft,
    "scientific-calculation-input.v1": ScientificCalculationInput,
    "scientific-calculation-output.v1": ScientificCalculationOutput,
}

LEGACY_METHOD_CONTRACTS = {
    name: ("specialist-input.v1", "specialist-advice.v1")
    for name in ("evidence_synthesis", "dataset_feasibility", "observational_methods", "policy_replay")
}

AGENT_CONTRACTS = {
    "workflow_compiler": ("workflow-context.v1", "workflow-blueprint.v1"),
    "formula_developer": ("formula-task.v1", "formula-program.v1"),
    "capability_developer": ("development-input.v1", "numerical-program.v1"),
    "work_mapper": ("research-context.v1", "research-route.v1"),
    "team_planner": ("team-input.v2", "team-proposal.v1"),
    "project_specialist": ("local-consultation.v1", "specialist-advice.v1"),
    "capability_reviewer": ("project-audit-input.v2", "project-assessment.v2"),
    "research_planner": ("planner-input.v1", "research-plan.v1"),
    "adaptive_planner": ("adaptive-input.v1", "adaptive-decision.v2"),
    "research_intake": ("research-request.v1", "research-brief.v1"),
    "literature_researcher": ("literature-request.v2", "literature-review.v1"),
    "experimental_designer": ("design-input.v3", "draft-design.v1"),
    "selection_designer": ("selection-input.v1", "selection-design.v1"),
    "selection_reviewer": ("selection-review-input.v1", "design-review.v2"),
    "plan_reviewer": ("design-review-input.v3", "design-review.v2"),
    "measurement_integrator": ("measurement-directions.v1", "measurement-draft.v1"),
    "results_analyst": ("research-analysis-input.v2", "research-analysis.v3"),
    "results_analysis_reviewer": ("research-analysis-review-input.v1", "research-analysis-review.v1"),
    "forecast_reviewer": ("forecast-review-input.v1", "forecast-review.v1"),
    "repair_referee": ("research-analysis-review-input.v1", "bounded-repair.v1"),
    "next_step_proposer": ("proposal-input.v4", "experiment-proposal.v3"),
    "project_summarizer": ("project-summary-input.v1", "project-summary-output.v1"),
    "scientific_check_reviewer": ("scientific-check-input.v1", "scientific-check-draft.v2"),
    "scientific_check_calculator": ("scientific-calculation-input.v1", "scientific-calculation-output.v1"),
}

# Historical snapshots pin all original Markdown and wire schemas.
ROLE_CONTRACTS = {**AGENT_CONTRACTS, **LEGACY_METHOD_CONTRACTS}

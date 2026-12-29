"""Reviewable research proposals from live or frozen evidence."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Literal
from uuid import uuid4

from .scientific_goal import goal_constraints, goal_context
from . import generic_campaign as campaign
from .approval import sha256_file
from .model_roles import invoke_role, save_role_record
from .planning import _validate_design, review_status
from .proposal_report import render_proposal_report
from .quantitative_checks import CONTEXT_KEY, CalculationPlan, calculation_digest, evaluate_calculations
from .role_contracts import Analysis, ResultsAnalysis, AnalysisReview, Decision, Evidence, ProposalResponse, RepairAssessment


def _snapshot(raw: object) -> Evidence:
    evidence = Evidence.model_validate(raw)
    for entries in (evidence.evidence, evidence.actions):
        ids = [entry.id for entry in entries]
        if len(ids) != len(set(ids)):
            raise ValueError("Evidence and candidate IDs must be unique within their respective lists.")
    return evidence


def read_replay(path: Path) -> Evidence:
    return _snapshot(json.loads(path.read_text(encoding="utf-8-sig")))


def campaign_evidence(charter_path: Path, root: Path, actions_path: Path | None,
                      *, follow_up_budget: int | None = None) -> Evidence:
    charter = campaign.load_charter(charter_path, root)
    state = campaign._state(root, charter)
    if (state / "run.lock").exists():
        raise ValueError("Wait for the active campaign step before requesting a proposal.")
    if (state / "charter.approval.json").is_file():
        campaign._approval(charter_path, root, charter, verify_current_environment=False)
    digest = sha256_file(charter_path)
    events = campaign._events(root, charter)
    completed = [event for event in events if event.get("type") == "completed"]
    rows = campaign._history(root, charter, events)
    initial_count = len(rows) - len(completed)
    items = [
        {"id": f"initial:{index}", "kind": "initial", "details": row}
        for index, row in enumerate(rows[:initial_count], 1)
    ]
    for row, event in zip(rows[initial_count:], completed, strict=True):
        items.append({"id": row["measurement_id"], "kind": "measurement", "details": {
            **row, "mlflow_run_id": event["mlflow_run_id"], "result_sha256": event["result_sha256"],
        }})
    remaining = max(0, min(charter["budget"]["max_total_measurements"] - len(rows),
                           charter["budget"]["max_new_measurements"] - len(completed)))
    started = {e["step"] for e in events if e["type"] == "started"}
    if started != {e["step"] for e in completed} or any(
        e["type"] in {"stopped", "failed", "decision_stop"} for e in events
    ):
        remaining = 0
    actions = []
    if actions_path is not None:
        path = (root / actions_path.expanduser()).resolve()
        if not path.is_relative_to(root.resolve()):
            raise ValueError("Candidate action file must be in the problem repository.")
        actions = json.loads(path.read_text(encoding="utf-8-sig"))
    context = {**goal_context(root), "charter_id": charter["charter_id"], "charter_sha256": digest,
               "objective": charter["goal"]["objective"], "inputs": charter["inputs"],
               "initial_policy": charter["policy"]}
    if (gp_path := state / "summary" / "gp-summary.json").is_file():
        gp = json.loads(gp_path.read_text(encoding="utf-8"))
        if gp.get("charter_id") == charter["charter_id"] and gp.get("measurements") == len(rows):
            context["gp_summary"] = {key: gp[key] for key in (
                "final_length_scale", "mean_absolute_error", "root_mean_squared_error",
            ) if key in gp}
    if follow_up_budget is not None:
        if follow_up_budget < 1 or not completed:
            raise ValueError("A follow-up needs a positive planning budget and recorded measurements.")
        context.update(parent_remaining_measurements=remaining, proposed_follow_up_only=True)
        remaining = follow_up_budget
    return _snapshot({
        "schema_version": 1, "source": "campaign", "question": charter["goal"]["question"],
        "remaining_measurements": remaining, "evidence": items, "actions": actions,
        "context": context,
    })


def _digest(snapshot: Evidence) -> str:
    text = json.dumps(snapshot.model_dump(mode="json"), sort_keys=True, allow_nan=False)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _check_citations(citations: list[str], known_ids: set[str], *, required: bool) -> None:
    if not set(citations) <= known_ids:
        raise ValueError("A role cited evidence IDs outside the snapshot.")
    if required and not citations:
        raise ValueError("This claim or decision requires an evidence citation.")


def _check_analysis(raw: dict, known_ids: set[str], snapshot: Evidence) -> dict:
    # Existing proposal records use the v2 analysis shape.
    schema = ResultsAnalysis if isinstance(raw, dict) and "condition_checks" in raw else Analysis
    analysis = schema.model_validate(raw).model_dump(mode="json")
    for check in analysis.get("condition_checks", []):
        _check_citations(check["evidence_ids"], known_ids, required=True)
    for key in ("fit_decision", "scientific_conclusion"):
        if analysis.get(key):
            _check_citations(analysis[key]["evidence_ids"], known_ids, required=True)
    for finding in analysis["findings"]:
        _check_citations(finding["evidence_ids"], known_ids, required=True)
    sufficiency = analysis["evidence_sufficiency"]
    if not snapshot.evidence:
        if sufficiency != "insufficient" or analysis["findings"]:
            raise ValueError("An empty evidence snapshot requires an insufficient analysis with no findings.")
    if sufficiency in {"insufficient", "incomplete", "conflicting"} and not analysis["uncertainties"]:
        raise ValueError(f"An {sufficiency} analysis must state at least one uncertainty.")
    if sufficiency == "conflicting" and len(analysis["competing_explanations"]) < 2:
        raise ValueError("A conflicting analysis must list at least two competing explanations.")
    return analysis


def _check_analysis_review(raw: dict, known_ids: set[str]) -> dict:
    review = AnalysisReview.model_validate(raw).model_dump(mode="json")
    for issue in review["issues"]:
        _check_citations(issue["evidence_ids"], known_ids, required=False)
    has_major_issue = any(issue["severity"] == "major" for issue in review["issues"])
    if review["verdict"] == "accept" and (has_major_issue or review["requested_changes"]):
        raise ValueError("An accepted analysis review cannot leave major issues or requested changes.")
    if review["verdict"] == "revise" and not any(change.strip() for change in review["requested_changes"]):
        raise ValueError("A revision review must request a concrete change to the analysis.")
    return review


def _check_decision(decision: dict, snapshot: Evidence, known_ids: set[str],
                    *, open_proposals: bool = False) -> int | None:
    """Validate the decision and return its measurement cost for proposals."""
    action = decision["action"]
    candidate_id = decision["candidate_id"]
    question = decision["question"]
    outcomes = decision["expected_outcomes"]
    method = decision.get("method_proposal")
    if not decision["rationale"].strip():
        raise ValueError("Decision needs a rationale.")
    _check_citations(decision["evidence_ids"], known_ids, required=bool(known_ids) and action != "ask")
    if action == "propose":
        cost_by_id = {candidate.id: candidate.measurement_cost for candidate in snapshot.actions}
        if method is not None:
            if not open_proposals or candidate_id is not None:
                raise ValueError("An open-ended method requires permission and a null candidate ID.")
            if not method["description"].strip() or method["measurement_cost"] < 0:
                raise ValueError("The proposed method needs a description and a nonnegative measurement cost.")
            cost = method["measurement_cost"]
        else:
            if candidate_id not in cost_by_id:
                raise ValueError("Proposed candidate is not in the snapshot.")
            cost = cost_by_id[candidate_id]
        if cost > snapshot.remaining_measurements:
            raise ValueError("Proposed candidate exceeds the remaining measurement budget.")
        if question is not None or len({item.strip() for item in outcomes if item.strip()}) < 2:
            raise ValueError("A proposal needs at least two distinct expected outcomes and a null question.")
        return cost
    if candidate_id is not None or method is not None or outcomes:
        raise ValueError("Only a proposal may select a candidate or supply expected outcomes.")
    if action == "ask" and (question is None or not question.strip()):
        raise ValueError("An ask needs a specific question.")
    if action == "stop" and question is not None:
        raise ValueError("A stop must use a null question.")


def _resolve_deadlock(snapshot: Evidence, packet: dict, record: dict, run_role) -> dict:
    """Authorize drafting a bounded diagnostic only. The scientific review stays unresolved."""
    reviews = record["analysis_reviews"]
    if not snapshot.remaining_measurements:
        raise ValueError("Repair requires an available measurement.")
    if len(reviews) != 2 or any(r["verdict"] != "revise" for r in reviews):
        raise ValueError("Repair review needs two disputed reviews.")
    context = {**packet["context"], "deadlock_reviews": reviews}
    raw = run_role("repair_referee", {"snapshot": {**packet, "context": context},
                                       "analysis": record["analysis"]})
    result = RepairAssessment.model_validate(raw).model_dump(mode="json")
    record["repair_assessment"] = result
    repair = result["repair"]
    if repair is None:
        raise ValueError("Repair declined: " + result["reason"])
    _validate_repair_scope(repair, snapshot, record)
    return _repair_decision(repair)


def _validate_repair_scope(repair: dict, snapshot: Evidence, record: dict) -> None:
    evidence_id = repair["measurement_id"]
    review = record["analysis_reviews"][-1]
    if snapshot.remaining_measurements < 1 or review["verdict"] != "revise":
        raise ValueError("A repair requires unresolved review and an available measurement.")
    affected = [e for e in snapshot.evidence if e.kind == "measurement"
                and evidence_id in (e.id, e.details.get("measurement_id"))]
    if len(affected) != 1:
        raise ValueError("A repair must identify the original measurement.")
    evidence_id = repair["measurement_id"] = affected[0].id
    if not any(evidence_id in issue["evidence_ids"] for issue in review["issues"]):
        raise ValueError("The independent review must cite the affected measurement.")
    for name, material in (("analyst_quote", record["analysis"]), ("reviewer_quote", review)):
        quote = repair[name].strip()
        if name == "analyst_quote":
            texts = [item["claim"] for item in material["findings"]] + material["uncertainties"]
        else:
            texts = [issue["explanation"] for issue in review["issues"]]
            texts.extend(review["requested_changes"] + review["unresolved_questions"])
        if len(quote) < 12 or not any(quote in value for value in texts):
            raise ValueError("The repair agreement must quote the existing analysis and review.")


def _repair_decision(scope: dict) -> dict:
    return {
        "action": "propose", "candidate_id": None, "question": None,
        "method_proposal": {"measurement_cost": 1, "description": (
            "Repair only on the same archived inputs. No new observations or changes to the scientific question. "
            f"Failure: {scope['defect']} Correction: {scope['correction']} "
            f"Verify independently: {scope['independent_check']} "
            f"Withhold the following until verified: {scope['withheld_claim']}"
        )},
        "rationale": "Recover a missing result while the prior analysis remains disputed. " + scope["defect"],
        "evidence_ids": [scope["measurement_id"]],
        "expected_outcomes": [
            "If the independent check passes, submit the recovered result for fresh scientific review.",
            "If the check fails or is inconclusive, leave the claim unresolved and preserve the diagnostics.",
        ],
    }


def checked_repair(record: dict, snapshot: Evidence) -> dict:
    """Check the exception boundary again before handing a draft to preparation."""
    if (record.get("status") != "repair_only" or record.get("execution_authorized") is not False
            or not record.get("open_proposals") or len(record.get("analysis_reviews", [])) != 2):
        raise ValueError("A repair requires an unexecuted two-review deadlock.")
    known = {item.id for item in snapshot.evidence}
    _check_analysis(record["analysis"], known, snapshot)
    for review in record["analysis_reviews"]:
        if _check_analysis_review(review, known)["verdict"] != "revise":
            raise ValueError("The original scientific review must remain unresolved.")
    if record.get("analysis_review") != record["analysis_reviews"][-1]:
        raise ValueError("The saved analysis review and the final verdict differ.")
    result = RepairAssessment.model_validate(record["repair_assessment"])
    if result.repair is None or not record.get("iterations"):
        raise ValueError("A repair requires a bounded scope and a reviewed design.")
    scope = result.repair.model_dump(mode="json")
    _validate_repair_scope(scope, snapshot, record)
    entry = record["iterations"][-1]
    if (entry["status"] != "ready_for_review" or review_status(entry["review"]) != "ready_for_review"
            or entry["review"]["verdict"] != "ready" or entry["design"]["measurement_budget"] != 1
            or record["decision"] != _repair_decision(scope) or record["decision"] != entry["decision"]):
        raise ValueError("Repair must match the one-job method and the reviewed design.")
    return scope


def follow_up_context(record: dict) -> dict:
    if record["status"] == "repair_only":
        return {"scope": "Unresolved. No prior scientific claim is approved. Reassess the original evidence.",
                "repair": record["repair_assessment"]["repair"]}
    return record["analysis"]


def final_experiment_constraints(question: str, remaining: int, cost: int) -> list[str]:
    """Keep the original objective visible when a design consumes the last measurement."""
    if remaining <= 0 or cost != remaining:
        return []
    return [
        f"Original research question: {question}",
        "Final experiment review: Identify the uncertainty most likely to change the answer to the "
        "original research question. Explain which possible results would change that answer and "
        "whether the available data can distinguish them. Compare the proposed test with the strongest "
        "feasible alternative within the same budget, or explain why none exists. Consider evidence "
        "independent of the current approach. The reviewer must record this comparison in findings "
        "and request revision if the plan misses a materially more informative feasible test. "
        "Accept an informative partial answer when the main claim cannot be resolved. State its limits.",
    ]


def propose(read_snapshot: Callable[[], Evidence], output_root: Path, *,
            mode: Literal["campaign", "replay"] = "replay",
            max_iterations: int | None = None, open_proposals: bool = False,
            resume_from: Path | None = None,
            calculation_plan: CalculationPlan | None = None) -> tuple[Path, dict]:
    if max_iterations is not None and max_iterations < 1:
        raise ValueError("--max-iterations must be positive.")
    snapshot = read_snapshot()
    digest = _digest(snapshot)
    payload = snapshot.model_dump(mode="json")
    if CONTEXT_KEY in snapshot.context:
        raise ValueError(f"Evidence context key {CONTEXT_KEY!r} is reserved for factory calculations.")
    artifact = evaluate_calculations(snapshot, calculation_plan, digest) if calculation_plan else None
    calculation_sha256 = calculation_digest(artifact) if artifact else None
    role_snapshot = payload
    if artifact:
        role_snapshot = {**payload, "context": {**payload["context"], CONTEXT_KEY: artifact["results"]}}
    # The action catalogue belongs to the proposer. Analysts and reviewers
    # assess the observations without treating options as supporting evidence.
    analysis_snapshot = {**role_snapshot, "actions": []}
    previous = None
    if resume_from is not None:
        previous = json.loads(resume_from.read_text(encoding="utf-8"))
        if (previous.get("status") != "rejected" or previous.get("iterations")
                or previous.get("snapshot_sha256") != digest or previous.get("evidence_mode") != mode
                or previous.get("open_proposals") != open_proposals or max_iterations is None):
            raise ValueError("Resume requires a rejected early proposal and its original evidence and proposal mode.")
        if previous.get("checked_calculations_sha256") != calculation_sha256:
            raise ValueError("Resume requires the original calculation plan and results.")
        completed_roles = [(trace.get("role_id"), trace.get("status")) for trace in previous.get("invocations", [])]
        roles = [role for role, _ in completed_roles]
        if (any(status != "valid" for _, status in completed_roles) or len(roles) not in {3, 5}
                or roles[:2] != ["results_analyst", "results_analysis_reviewer"]
                or roles[-1] != "next_step_proposer"
                or any(roles[index:index + 2] != ["results_analyst", "results_analysis_reviewer"]
                       for index in range(2, len(roles) - 1, 2))):
            raise ValueError("Resume requires validated analyst, independent review, and proposer outputs.")
        known_ids = {item.id for item in snapshot.evidence}
        previous["analysis"] = _check_analysis(previous.get("analysis"), known_ids, snapshot)
        previous["analysis_review"] = _check_analysis_review(previous.get("analysis_review"), known_ids)
        if previous["analysis_review"]["verdict"] != "accept":
            raise ValueError("Resume requires an analysis accepted by the independent reviewer.")
        previous["decision"] = Decision.model_validate(previous.get("decision")).model_dump(mode="json")
    directory = output_root / uuid4().hex
    directory.mkdir(parents=True, exist_ok=False)
    path = directory / "proposal.json"
    traces: list[dict] = list(previous["invocations"]) if previous else []
    record = {"schema_version": 1, "evidence_mode": mode, "snapshot_sha256": digest, "created_at": campaign._now(),
              "status": "pending", "invocations": traces, "execution_authorized": False,
              "open_proposals": open_proposals}
    if previous:
        record["resumed_from"] = str(resume_from.resolve())
    iterations: list[dict] = []
    if max_iterations is not None:
        record.update(schema_version=2, iterations=iterations, max_iterations=max_iterations)
    campaign._json(directory / "evidence.json", payload)
    if artifact:
        campaign._json(directory / "calculations.json", artifact)
        record.update(checked_calculations_sha256=calculation_sha256,
                      checked_calculations=artifact["results"])
    save_role_record(path, record)

    def run_role(role: str, role_payload: dict, number: int | None = None) -> dict:
        trace = {"iteration": number} if max_iterations is not None else {}
        traces.append(trace)
        try:
            return invoke_role(role, role_payload, trace)
        finally:
            save_role_record(path, record)

    try:
        known_ids = {item.id for item in snapshot.evidence}
        analysis = previous["analysis"] if previous else run_role("results_analyst", {
            "snapshot": analysis_snapshot, "previous_analysis": None, "previous_review": None,
        })
        analysis = _check_analysis(analysis, known_ids, snapshot)
        record["analysis"] = analysis
        repair = None
        if previous:
            record["analysis_reviews"] = previous.get("analysis_reviews", [previous["analysis_review"]])
            record["analysis_review"] = previous["analysis_review"]
        else:
            reviews = []
            for review_round in range(1, 3):
                review = run_role("results_analysis_reviewer", {
                    "snapshot": analysis_snapshot, "analysis": analysis,
                }, review_round)
                review = _check_analysis_review(review, known_ids)
                reviews.append(review)
                record["analysis_reviews"] = reviews
                record["analysis_review"] = review
                if review["verdict"] == "accept":
                    break
                if review_round == 2:
                    if not open_proposals or snapshot.remaining_measurements < 1:
                        raise ValueError("Analysis remained unresolved after one revision and a second independent review.")
                    repair = _resolve_deadlock(snapshot, analysis_snapshot, record, run_role)
                    break
                analysis = run_role("results_analyst", {
                    "snapshot": analysis_snapshot, "previous_analysis": analysis, "previous_review": review,
                }, review_round)
                analysis = _check_analysis(analysis, known_ids, snapshot)
                record["analysis"] = analysis
                save_role_record(path, record)
        save_role_record(path, record)
        revision = None
        status = "ready_for_review"
        # Advisory mode can use a second pass only for a final-job revision.
        pass_limit = max_iterations if max_iterations is not None else 2
        for number in range(1, pass_limit + 1):
            if repair:
                decision = repair
            elif previous and number == 1:
                decision = previous["decision"]
            else:
                response = run_role("next_step_proposer", {
                    "snapshot": role_snapshot, "analysis": analysis, "analysis_review": record["analysis_review"],
                    "revision": revision, "open_proposals": open_proposals,
                }, number)
                decision = ProposalResponse.model_validate(response).to_decision().model_dump(mode="json")
            record["decision"] = decision
            cost = _check_decision(decision, snapshot, known_ids, open_proposals=open_proposals)
            if max_iterations is None:
                if not repair and (snapshot.remaining_measurements != 1 or cost != 1):
                    break
                # A single remaining job also needs review in the advisory workflow.
                # Allow one correction without spending another measurement.
                max_iterations = pass_limit
                record.update(schema_version=2, iterations=iterations, max_iterations=pass_limit)
            entry = {"number": number, "decision": decision, "status": "pending"}
            iterations.append(entry)
            if decision["action"] != "propose":
                status = "needs_clarification" if decision["action"] == "ask" else "ready_for_review"
                entry["status"] = status
                break
            method = decision.get("method_proposal")
            if method is None:
                candidate = next(item for item in snapshot.actions if item.id == decision["candidate_id"])
                method = candidate.model_dump(mode="json")
            cited = [item for item in payload["evidence"] if item["id"] in decision["evidence_ids"]]
            evidence_context = {"evidence": cited}
            if repair:
                evidence_context["repair_scope"] = record["repair_assessment"]["repair"]
            else:
                evidence_context["analysis"] = analysis
            if artifact:
                evidence_context[CONTEXT_KEY] = artifact["results"]
            evidence_context = json.dumps(evidence_context, ensure_ascii=False)
            brief = {
                "question": method["description"],
                "hypotheses": decision["expected_outcomes"],
                "constraints": [
                    f"Proposed method: {json.dumps(method, ensure_ascii=False)}",
                    f"Use at most {cost} new measurements. Separate approval is required.",
                    "The draft measurement_budget counts new calls only. Report any reused data separately.",
                    *(["Only an isolated repair is authorized for design review. A ready verdict requires an "
                       "independent check, unchanged inputs and scientific scope, preservation of validated "
                       "results and no reliance on the withheld claim. Never authorize execution or infer "
                       "the missing result."] if repair else []),
                    *(["This is a retrospective analysis. Its measurement_budget must be zero. Treat simulator oracle "
                       "lookups in the existing library as evaluation only and never as adaptive acquisitions."]
                      if cost == 0 else []),
                    *goal_constraints(snapshot.context),
                    *(["The problem's selection budget applies to the full study. This proposal consumes only "
                       "the specified action cost. Keep the original frozen control and evidence rule."]
                      if snapshot.context.get("scientific_goal", {}).get("selection") else []),
                    *final_experiment_constraints(snapshot.question, snapshot.remaining_measurements, cost),
                    f"Proposer rationale: {decision['rationale']}",
                    f"Cited prior measurements and analysis: {evidence_context}",
                ],
                "open_questions": [],
            }
            same_candidate = revision and revision["previous_decision"]["candidate_id"] == decision["candidate_id"]
            design_revision = ({key: revision[key] for key in ("previous_design", "previous_review")}
                               if same_candidate else None)
            design = run_role("experimental_designer", {
                "brief": brief, "available_methods": [], "revision": design_revision,
            }, number)
            entry["design"] = design
            _validate_design(design, [], cost)
            review = run_role("plan_reviewer", {
                "brief": brief, "design": design,
                "previous_review": revision["previous_review"] if same_candidate else None,
            }, number)
            status = review_status(review)
            entry.update(review=review, status=status)
            save_role_record(path, record)
            if status != "needs_revision":
                break
            revision = {"previous_decision": decision, "previous_design": design, "previous_review": review}
        if _digest(read_snapshot()) != digest:
            raise ValueError("Evidence changed during proposal generation. Request a new proposal.")
        record["status"] = "repair_only" if repair and status == "ready_for_review" else status
        if record["status"] == "repair_only":
            checked_repair(record, snapshot)
            save_role_record(directory / "repair-design.json", {
                "status": "ready_for_review", "scope": "repair_only", "execution_authorized": False,
                "design": iterations[-1]["design"], "review": iterations[-1]["review"],
            })
    except (OSError, RuntimeError, ValueError) as error:
        if iterations and iterations[-1]["status"] == "pending":
            iterations[-1].update(status="rejected", error=str(error))
        record.update(status="rejected", error=str(error))
    save_role_record(path, record)
    render_proposal_report(path)
    return path, record

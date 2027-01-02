"""Create and review a scientific design through the factory research roles."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .selection import selection_input, validate_selection
from .role_contracts import ScientificGoal
from .scientific_goal import goal_constraints, goal_context, project_config
from .team_learning import MAX_ROUNDS, project_summary
from .literature_history import SourceLedger, fingerprint, load_policy
from .model_roles import invoke_role, save_role_record
from .research_planner import design_context, plan_research
from .role_contracts import GroundedLiteratureRequest, ResearchRequest


def read_request(path: Path) -> ResearchRequest:
    if path.suffix.lower() not in {".md", ".txt", ".json"}:
        raise ValueError("Research request must be a Markdown, text, or JSON file.")
    content = path.read_text(encoding="utf-8-sig").strip()
    if path.suffix.lower() == ".json":
        return ResearchRequest.model_validate_json(content)
    return ResearchRequest(question=content, context="", constraints=[])


def _validate_design(design: dict, methods: list[str], max_measurements: int | None) -> None:
    chosen_methods = design["methods"]
    if not chosen_methods or any(not value.strip() for value in chosen_methods):
        raise ValueError("Draft design must identify at least one method.")
    if len(chosen_methods) != len(set(chosen_methods)):
        raise ValueError("Draft design methods must be unique.")
    if methods and not set(chosen_methods) <= set(methods):
        raise ValueError("Draft design selected a method outside the supplied list.")
    if not design["primary_metric"].strip() or not design["stopping_rule"].strip():
        raise ValueError("Draft design needs a primary metric and stopping rule.")
    budget = design["measurement_budget"]
    minimum = 0 if max_measurements == 0 else 1
    if budget < minimum or (max_measurements is not None and budget > max_measurements):
        raise ValueError("Draft design measurement budget is outside the requested limits.")


def review_status(review: dict) -> str:
    if review["unresolved_questions"]:
        return "needs_clarification"
    if review["verdict"] == "revise" or review["requested_changes"]:
        return "needs_revision"
    return "ready_for_review"


def draft_design(
    request: ResearchRequest,
    available_methods: list[str],
    max_measurements: int | None,
    project_root: Path,
    *,
    max_iterations: int = 1,
    literature_queries: list[str] | None = None,
    literature_documents: list[dict] | None = None,
    literature_policy: Path | None = None,
    plan_skills: bool = False,
    planning_only: bool = False,
    skill_rounds: int | None = None,
    goal: str | None = None,
) -> tuple[Path, dict]:
    if not request.question.strip() or any(not value.strip() for value in request.constraints):
        raise ValueError("The research question and supplied constraints must be nonempty.")
    methods = [method.strip() for method in available_methods]
    if "" in methods or len(methods) != len(set(methods)):
        raise ValueError("Available methods must be nonempty and unique.")
    if max_measurements is not None and max_measurements < 0:
        raise ValueError("--max-measurements must be nonnegative.")
    if max_iterations < 1:
        raise ValueError("--max-iterations must be positive.")
    if skill_rounds is None:
        planning_settings = project_config(project_root).get("planning", {})
        if not isinstance(planning_settings, dict):
            raise ValueError("Expected a [planning] table in research-factory.toml.")
        skill_rounds = planning_settings.get("skill_rounds", 0)
    if type(skill_rounds) is not int or not 0 <= skill_rounds <= MAX_ROUNDS:
        raise ValueError(f"Supply an integer between 0 and {MAX_ROUNDS} for --skill-rounds.")
    default_policy = project_root / "literature-policy.json"
    if default_policy.exists() or default_policy.is_symlink():
        if literature_policy and default_policy.resolve() != literature_policy.expanduser().resolve():
            raise ValueError("The project's historical literature policy takes precedence.")
        literature_policy = default_policy
    historical = literature_policy is not None
    ledger = None
    literature_request = None
    if historical or literature_queries or literature_documents is not None:
        queries = literature_queries or [request.question]
        if historical:
            policy, literature_documents = load_policy(literature_policy.expanduser(), literature_documents)
            ledger = SourceLedger(policy, literature_documents, queries)
            literature_documents = ledger.documents
        if not historical or literature_documents:
            literature_request = GroundedLiteratureRequest(queries=queries, documents=literature_documents)
            if not historical:
                ledger = SourceLedger(None, literature_documents, queries)

    request_payload = request.model_dump(mode="json")
    supplied = goal_context(project_root)
    if goal is not None:
        if not goal.strip():
            raise ValueError("Supply a nonempty research goal.")
        request_payload["context"] += "\nResearcher's objective: " + goal.strip()
    selection = selection_input(supplied)
    if selection:
        specified = selection["scientific_goal"]["selection"]["budget"]
        if max_measurements is not None and specified > max_measurements:
            raise ValueError("Selection budget exceeds the supplied measurement limit.")
        max_measurements = specified
    project_constraints = goal_constraints(supplied)
    supplied_constraints = [*project_constraints, *request.constraints]
    if max_measurements is not None:
        supplied_constraints.append(f"Use at most {max_measurements} measurements.")
    request_payload["constraints"] = supplied_constraints
    design_id = f"design-{uuid4().hex}"
    directory = project_root / "plans" / "_designs" / design_id
    directory.mkdir(parents=True)
    path = directory / "design.json"
    traces: list[dict] = []
    iterations: list[dict] = []
    record = {
        "schema_version": 2,
        "design_id": design_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "pending",
        "execution_authorized": False,
        "request": request_payload,
        **selection,
        "available_methods": methods,
        "max_measurements": max_measurements,
        "max_iterations": max_iterations,
        "iterations": iterations,
        "invocations": traces,
    }

    def save():
        if ledger:
            save_role_record(path.with_name("sources.json"), ledger.data)
            record["source_ledger"] = {"file": "sources.json", "mode": ledger.data["mode"],
                                       "sha256": fingerprint(ledger.data)}
        save_role_record(path, record)

    def run_role(role_id: str, payload: dict, iteration: int | None = None) -> dict:
        trace = {"iteration": iteration}
        if role_id == "project_specialist":
            trace["skill_id"] = payload["assignment"]["role"]
        if historical:
            trace["historical"] = True
        traces.append(trace)
        try:
            if ledger:
                ledger.validate(payload)
                ledger.record_delivery(role_id, payload)
            answer = invoke_role(role_id, payload, trace)
            if ledger:
                if role_id == "literature_researcher":
                    ledger.record_search(trace)
                    ledger.record_review(answer)
                ledger.validate(answer, check_citations=role_id in {
                    "experimental_designer", "plan_reviewer", "selection_designer", "selection_reviewer"
                } or "assignment" in payload or role_id in {
                    "research_planner", "team_planner", "capability_reviewer"
                })
            return answer
        except (OSError, ValueError, RuntimeError):
            if ledger and role_id == "literature_researcher" and "search_actions" not in ledger.data:
                ledger.record_search(trace)
            trace["status"] = "failed"
            raise
        finally:
            save()

    save()
    try:
        if historical:
            if not ledger.documents:
                raise ValueError("No eligible prior sources. See the private source ledger.")
            ledger.validate([request_payload, methods, ledger.data["queries"]])
        if literature_request:
            record["literature_request"] = literature_request.model_dump(mode="json")
            record["literature"] = run_role("literature_researcher", record["literature_request"])
        intake = request_payload
        if planning_only or plan_skills or skill_rounds:
            objective = "\n".join(project_constraints) or goal or request.question
            library = None if historical else project_root / "plans" / "_skills" / "catalog.json"
            plan_research(record, objective, run_role, save, rounds=skill_rounds, library=library)
            if "project" in record:
                save_role_record(path.with_name("project.json"), record["project"])
                path.with_name("project.md").write_text(project_summary(record), encoding="utf-8")
                if record["project"]["status"] != "ready":
                    record["status"] = "needs_clarification"
                    save()
                    return path, record
            if planning_only:
                record["status"] = "planned"
                save()
                return path, record
            intake = {**request_payload, "context": request_payload["context"] + "\n" + design_context(record)}
        brief = run_role("research_intake", intake)
        record["brief"] = brief
        if not brief["question"].strip():
            raise ValueError("Research intake returned an empty question.")
        brief["constraints"] = list(dict.fromkeys([*supplied_constraints, *brief["constraints"]]))

        revision = None
        for number in range(1, max_iterations + 1):
            entry = {"number": number, "status": "pending"}
            iterations.append(entry)
            designer = "selection_designer" if selection else "experimental_designer"
            reviewer = "selection_reviewer" if selection else "plan_reviewer"
            design = run_role(designer, {
                **selection,
                "brief": brief, "available_methods": methods, "revision": revision,
                **({"literature": record["literature"]} if literature_request else {}),
            }, number)
            entry["design"] = design
            _validate_design(design, methods, max_measurements)
            if selection:
                validate_selection(ScientificGoal.model_validate(selection["scientific_goal"]), design)
            review = run_role(reviewer, {
                **selection,
                "brief": brief, "design": design,
                "previous_review": revision["previous_review"] if revision else None,
                **({"literature": record["literature"]} if literature_request else {}),
            }, number)
            status = review_status(review)
            entry.update(review=review, status=status)
            record.update(design=design, review=review, status=status)
            save()
            if status != "needs_revision":
                break
            revision = {"previous_design": design, "previous_review": review}
    except (OSError, ValueError, RuntimeError) as error:
        if iterations and iterations[-1]["status"] == "pending":
            iterations[-1].update(status="rejected", error=str(error))
        record.update(status="rejected", error=str(error))
    save()
    return path, record

"""Select advisory roles by scientific purpose before drafting a design."""

import json

from .model_roles import load_role
from .methods import CHECKS, advisory, consult
from .role_contracts import AGENT_CONTRACTS, ResearchPlan


def planning_catalog() -> dict:
    """Separate callable advisors from roles with their own workflow contracts."""
    skills = [{"role": name, "capability": advisory(name).purpose} for name in CHECKS]
    follow_up_roles = []
    for name in AGENT_CONTRACTS:
        if name in {"research_planner", "work_mapper", "team_planner", "project_specialist", "capability_reviewer",
                    "workflow_compiler", "capability_developer", "formula_developer"}:
            continue
        heading = load_role(name).instructions.splitlines()[0].removeprefix("# ").strip()
        follow_up_roles.append({"role": name, "capability": heading})
    return {"skills": skills, "follow_up_roles": follow_up_roles}


def validate_roles(plan: ResearchPlan, catalog: dict) -> None:
    for tasks, options in ((plan.assignments, "skills"), (plan.follow_up, "follow_up_roles")):
        available = {skill["role"] for skill in catalog[options]}
        selected = [item.role for item in tasks]
        if not set(selected) <= available or len(selected) != len(set(selected)):
            raise ValueError(f"Choose distinct planning roles from {options}.")


def plan_research(record: dict, goal: str, run_role, save, *, rounds=0, library=None) -> None:
    catalog = planning_catalog()
    context = {
        "request": record["request"],
        "goal": goal,
        "available_methods": record["available_methods"],
        "literature": record.get("literature"),
    }
    if rounds:
        from .team_learning import refine_team

        refine_team(record, context, catalog, run_role, save, rounds, library)
        return
    record["planning_input"] = {**context, **catalog}
    result = run_role("research_planner", record["planning_input"])
    plan = ResearchPlan.model_validate(result)
    validate_roles(plan, catalog)
    record["research_plan"] = plan.model_dump(mode="json")
    advice = {}
    record["specialist_advice"] = advice
    save()
    for assignment in plan.assignments:
        payload = {**context, "assignment": assignment.model_dump(mode="json")}
        advice[assignment.role] = consult(assignment.role, payload, run_role)
        save()


def design_context(record: dict) -> str:
    handoff = {"plan": record["research_plan"], "advice": record["specialist_advice"]}
    if "project" in record:
        handoff["project"] = {k: record["project"][k] for k in ("route", "criteria", "work_packages", "checks")}
    return (
        "Advisory planning notes. Evaluate these as proposals, preserve the original "
        "goal and constraints, and carry material evidence gaps into open questions.\n"
        + json.dumps(handoff, ensure_ascii=False)
    )

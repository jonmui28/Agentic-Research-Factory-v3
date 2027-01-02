"""Iterate on project expertise without changing the factory's execution roles."""

import json
from pathlib import Path

from .research_planner import validate_roles
from .methods import CHECKS, consult
from .role_contracts import ProjectAssessment, ResearchRoute, SkillProfile, TeamProposal

MAX_ROUNDS = 4
MAX_PROFILES = 24


def read_library(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {}
    data = json.loads(path.read_bytes())
    if not isinstance(data, list) or len(data) > MAX_PROFILES:
        raise ValueError("Invalid project skill library.")
    profiles = {}
    for raw in data:
        item = SkillProfile.model_validate(raw)
        if item.role in profiles:
            raise ValueError("Duplicate project specialist ID.")
        profiles[item.role] = item.model_dump(mode="json")
    return profiles


def keep_profiles(path: Path, additions: dict) -> None:
    """Merge under a short exclusive lock and publish a complete file atomically."""
    path.parent.mkdir(exist_ok=True, parents=True)
    lock = path.with_suffix(".lock")
    stream = lock.open("x", encoding="utf-8")
    try:
        with stream:
            catalog = read_library(path)
            for name, item in additions.items():
                if name in catalog and catalog[name] != item:
                    raise ValueError(f"A different specialist already uses {name}.")
                catalog[name] = item
            if len(catalog) > MAX_PROFILES:
                raise ValueError("Project skill library is full. Review unused profiles.")
            json.dump(list(catalog.values()), stream, indent=2, ensure_ascii=False)
            stream.write("\n")
        lock.replace(path)
    except BaseException:
        lock.unlink(missing_ok=True)
        raise


def assess(review: ProjectAssessment, criteria: list[str], owners: set[str], route: ResearchRoute) -> str:
    ids = sorted(item.criterion for item in review.checks)
    if ids != list(range(1, len(criteria) + 1)):
        raise ValueError("Review each original criterion exactly once.")
    if any(step.owner not in owners for step in review.work_packages):
        raise ValueError("Work package owners must be consulted or scheduled follow-up roles.")
    mapped = set()
    for package in review.work_packages:
        for n in package.steps:
            if not 1 <= n <= len(route.steps):
                raise ValueError("Work packages must refer to existing research steps.")
            if not set(route.steps[n - 1].prerequisites) <= mapped:
                raise ValueError("Schedule prerequisites before dependent research steps.")
            mapped.add(n)
    outcomes = {item.outcome for item in review.checks}
    if "external_blocker" in outcomes:
        return "blocked"
    if "skill_gap" in outcomes:
        return "revise"
    for n, step in enumerate(route.steps, 1):
        if step.priority == "essential" and n not in mapped:
            raise ValueError(f"Missing work package for essential step {n}: {step.task}")
    return "ready"


def project_summary(record: dict) -> str:
    """Render a readable handoff from the reviewed record, without another model call."""
    project = record["project"]
    plan = record["research_plan"]
    lines = ["# " + project["request"]["question"], "",
             f"**Planning status** · {project['status']} · {len(record['team_history'])} round(s)",
             "", plan["objective"], "", "## First step", "", plan["next_step"]]
    if project["status"] != "ready":
        lines[-1] = "Resolve the outstanding checks below before starting work."
    for heading, items in (("Researcher decisions", plan["open_questions"]),
                           ("Deferred work", plan["deferred"]),
                           ("Constraints", project["request"]["constraints"])):
        if items:
            lines.extend(["", f"## {heading}", "", *("- " + item for item in items)])
    lines.extend(["", "## Research steps and skills"])
    for n, need in enumerate(project["route"]["steps"], 1):
        owners = [p["owner"] for p in project["work_packages"] if n in p["steps"]]
        owner = ", ".join(dict.fromkeys(owners)) or ("Deferred" if need["priority"] == "helpful" else "Unassigned")
        lines.extend(["", f"### {n}. {need['task']} ({need['priority']})", "", need["rationale"], "",
                      f"**Skill needed** · {need['capability']}", "", f"**Owner** · {owner}"])
        if need["prerequisites"]:
            lines.extend(["", "**Requires steps** · " + ", ".join(map(str, need["prerequisites"]))])
    lines.extend(["", "## Work packages"])
    for index, step in enumerate(project["work_packages"], 1):
        method = f" · {step['method']}" if "method" in step else ""
        lines.extend(["", f"### {index}. {step['owner']}{method}", "",
                      "**Research steps** · " + ", ".join(map(str, step["steps"])), "", step["deliverable"], "",
                      "**Inputs**", "", *("- " + item for item in step["inputs"]), "",
                      step["procedure"], "", "**Acceptance test**", "", step["acceptance_test"]])
    lines.extend(["", "## Readiness review"])
    for check in sorted(project["checks"], key=lambda item: item["criterion"]):
        n = check["criterion"]
        lines.extend(["", f"### {n}. {check['outcome']}", "", project["criteria"][n - 1],
                      "", check["basis"], "", check["action"]])
    lines.extend(["", "The review evaluates the proposed design. Research execution requires separate authorization.",
                  "", "[Project specification](project.json) · [Consultations and review history](design.json)", ""])
    return "\n".join(lines)


def refine_team(record: dict, context: dict, catalog: dict, run_role, save, rounds: int, library: Path | None) -> None:
    profiles = read_library(library)
    original = set(profiles)
    route = ResearchRoute.model_validate(run_role("work_mapper", context, 1))
    record["route"] = route.model_dump(mode="json")
    save()
    history = []
    consultations = []
    criteria = []
    previous = None
    advice = {}
    record.update(skill_rounds=rounds, team_history=history, specialist_advice=advice,
                  initial_profiles=list(profiles.values()))
    for number in range(1, rounds + 1):
        packet = {**context, **catalog, "route": record["route"],
                  "profiles": list(profiles.values()), "criteria": criteria,
                  "consultations": consultations, "previous_review": previous,
                  "rounds_left": rounds - number + 1}
        result = run_role("team_planner", packet, number)
        proposal = TeamProposal.model_validate(result)
        # A reused project profile is callable only as a consultation. Give the
        # planner one correction before dispatch, preserving the original request.
        if any(task.role in profiles for task in proposal.plan.follow_up):
            request = context["request"]
            correction = (
                "The previous proposal used a project profile in follow_up. "
                "Use local profiles only in assignments. Choose distinct follow_up roles "
                "from follow_up_roles, or leave follow_up empty. Preserve the acceptance criteria."
            )
            criteria = criteria or proposal.criteria
            retry = {**packet, "criteria": criteria,
                     "request": {**request, "constraints": [*request["constraints"], correction]}}
            result = run_role("team_planner", retry, number)
            proposal = TeamProposal.model_validate(result)
        if len(set(proposal.criteria)) != len(proposal.criteria) or (criteria and proposal.criteria != criteria):
            raise ValueError("Preserve distinct acceptance criteria across team rounds.")
        criteria = proposal.criteria
        plan = proposal.plan
        selected = {a.role for a in plan.assignments}
        if len(plan.assignments) > 4:
            raise ValueError("Choose at most four consultations per round.")
        for item in proposal.additions:
            if item.role in profiles or item.role not in selected:
                raise ValueError("Each new skill must have a unique, assigned local ID.")
            profiles[item.role] = item.model_dump(mode="json")
        choices = catalog["skills"] + [{"role": name} for name in profiles]
        validate_roles(plan, {**catalog, "skills": choices})
        entry = {"round": number, "proposal": result, "status": "consulting"}
        history.append(entry)
        record["research_plan"] = result["plan"]
        record["consultations"] = consultations
        save()
        repeated = {(c["assignment"]["role"], c["assignment"]["task"]) for c in consultations}
        if previous and not any((a.role, a.task) not in repeated for a in plan.assignments):
            entry["status"] = "stalled"
            record["project"]["status"] = "stalled"
            save()
            return
        for assignment in plan.assignments:
            task = assignment.model_dump(mode="json")
            if (assignment.role, assignment.task) in repeated:
                continue
            payload = {**context, "assignment": task}
            role_id = assignment.role
            if role_id in profiles:
                payload["profile"] = profiles[role_id]
                role_id = "project_specialist"
            response = consult(role_id, payload, run_role, number)
            consultations.append({"assignment": task, "advice": response})
            advice[assignment.role] = response
            save()

        in_use = [p for name, p in profiles.items() if name in advice]
        packet = {**context, "route": record["route"], "criteria": criteria, "plan": result["plan"], "profiles": in_use,
                  "consultations": consultations, "previous_review": previous}
        previous = run_role("capability_reviewer", packet, number)
        review = ProjectAssessment.model_validate(previous)
        owners = set(advice) | {a.role for a in plan.follow_up}
        status = assess(review, criteria, owners, route)
        packages = []
        for package in review.work_packages:
            item = package.model_dump()
            if package.owner in CHECKS or package.owner in profiles:
                item.update(owner="experimental_designer", method=package.owner)
            packages.append(item)
        if status == "revise" and number == rounds:
            status = "round_limit"
        entry.update(status=status, review=previous)
        record["project"] = {
            "status": status, "goal": context["goal"], "request": context["request"],
            "route": record["route"], "criteria": criteria, **previous, "follow_up": result["plan"]["follow_up"],
            "work_packages": packages,
            "specialists": sorted(advice), "profiles": in_use, "consultations": consultations,
            "open_questions": result["plan"]["open_questions"], "deferred": result["plan"]["deferred"],
            "next_step": result["plan"]["next_step"],
            "execution_authorized": False,
        }
        save()
        if status == "ready" and library is not None:
            additions = {name: profiles[name] for name in profiles if name not in original}
            if additions:
                keep_profiles(library, additions)
                record["saved_skills"] = list(additions)
                save()
        if status != "revise":
            return

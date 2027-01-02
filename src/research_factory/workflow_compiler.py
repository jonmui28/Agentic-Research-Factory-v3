"""Translate declared scientific requirements into constrained stage bindings."""
import json

from . import methods, workflow_tools
from .approval import sha256_file
from .capability_contracts import Blueprint
from .model_roles import invoke_role
from .research_project import Stage, digest, inside, write_new, load, request_for_planning
from .workflow_science import SCHEMAS

MODES = set(SCHEMAS) | {"fixed", "adaptive"}


def discriminate(contrasts):
    results = []
    for contrast in contrasts:
        issues = []
        for label, values in (("arms", contrast.arms), ("explanations", [r.explanation for r in contrast.rivals]),
                              ("predictions", [r.prediction for r in contrast.rivals])):
            if len({v.strip().casefold() for v in values}) != len(values):
                issues.append(f"Distinguish competing {label}.")
        if len(contrast.varies) != 1:
            issues.append("Separate the changed components before attributing a mechanism.")
        if {x.strip().casefold() for x in contrast.controls} & {x.strip().casefold() for x in contrast.varies}:
            issues.append("A matched factor cannot also vary.")
        results.append({**contrast.model_dump(), "issues": issues})
    return results


def resolve(project, root):
    catalog = methods.builtins()
    stages, decisions = {}, []
    for need in project.requirements:
        method = catalog.get(need.capability)
        source = project.inputs.get(need.input_key)
        if need.needs != "procedure":
            status = {"evidence": "requires_evidence", "decision": "requires_clarification",
                      "permission": "requires_authorization", "infeasible": "infeasible",
                      "protocol": "protocol_only"}[need.needs]
        elif method is None or method.name not in MODES:
            status = "requires_development"
        elif method.output != need.expected_output:
            status = "requires_clarification"
        elif not source or not inside(root, source).is_file():
            status = "requires_evidence"
        elif method.tool not in project.allow:
            status = "requires_authorization"
        else:
            status = "ready_for_planning"
            mode = method.name
            if mode in stages and stages[mode].source != source:
                raise ValueError("Resolve competing sources for one method.")
            if mode not in stages:
                stages[mode] = Stage(mode=mode, source=source, reason=need.objective,
                                     cost=max(1, project.budget) if mode in ("fixed", "adaptive") else 1)
            stages[mode].route_steps.extend(need.route_steps)
        decisions.append({**need.model_dump(), "status": status})
    return list(stages.values()), decisions


def _packet(root, project):
    request = request_for_planning(root)
    route = []
    if project.plan:
        saved = json.loads(inside(root, project.plan).read_bytes())
        route = [f"{i}. {s['priority']} {s['task']} ({s['capability']})"
                 for i, s in enumerate(saved["route"]["steps"], 1)]
    supported = [f"{m.key} produces {m.output} from {m.inputs}. {m.purpose}"
                 for m in methods.builtins().values() if m.name in MODES | {"discrimination"}]
    return dict(question=request.question, goal=project.goal, context=request.context,
                constraints=request.constraints, available_inputs=list(project.inputs), supported=supported, route=route)


def discover(root):
    project = load(root)
    workflow_tools.require(project, ["model", "network"])
    if project.stages or project.requirements:
        raise ValueError("Discovery requires an unbound project.")
    packet = _packet(root, project)
    trace = {}
    spec = Blueprint.model_validate(invoke_role("workflow_compiler", packet, trace))
    artifact = {"blueprint": spec.model_dump(), "source": sha256_file(inside(root, "research.json")),
                "input_digest": digest(packet), "trace": {k: trace.get(k) for k in
                    ["role_sha256", "model", "prompt_sha256", "output_sha256"]}}
    key = digest(artifact)
    dest = inside(root, f"plans/_blueprints/{key}.json")
    if not dest.exists():
        write_new(dest, artifact)
    return {"status": "draft", "blueprint": key, "file": str(dest), "proposal": spec.model_dump(),
            "next_action": "Check transcribed counts and assumptions before planning. No execution authorized."}


def bind(root, project, key):
    if not key:
        return project, []
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("Invalid blueprint digest.")
    saved = json.loads(inside(root, f"plans/_blueprints/{key}.json").read_bytes())
    if (digest(saved) != key or saved["source"] != sha256_file(inside(root, "research.json"))
            or saved["input_digest"] != digest(_packet(root, project))):
        raise ValueError("Stale or changed blueprint.")
    spec = Blueprint.model_validate(saved["blueprint"])
    if project.stages or project.requirements:
        raise ValueError("Cannot replace existing bindings.")
    if spec.survey:
        a, b = spec.survey.first, spec.survey.second
        if all(len(g) == 4 and g.isdecimal() for g in (a, b)) and int(a) > int(b):
            spec.survey.first, spec.survey.second = b, a
            spec.assumptions.append(f"Reordered transcribed years for forward change. Check {a} minus {b}.")
        if "survey" in project.inputs:
            raise ValueError("Cannot replace supplied survey.")
        file = f"plans/_blueprints/{key}-survey.json"
        path = inside(root, file)
        if not path.exists():
            write_new(path, spec.survey.model_dump())
        if json.loads(path.read_bytes()) != spec.survey.model_dump():
            raise ValueError("Extracted evidence changed.")
        project.inputs["survey"] = file
    project.requirements = spec.requirements
    project.contrasts.extend(spec.contrasts)
    return project, spec.assumptions

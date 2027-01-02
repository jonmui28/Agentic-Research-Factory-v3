"""Compile, inspect and run project-owned research workflows."""
import json
import platform
import math
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path

from . import methods, workflow_tools as tools, workflow_compiler as compiler, executable_skills as executable
from .approval import sha256_file
from .model_roles import _manifest
from .research_project import MODES, Stage, digest, inside, load, write_new
from .role_contracts import ResearchRoute
from .workflow_learning import Challenge, learn, accepts
from .workflow_science import SCHEMAS
from .workflow_findings import check_acceptance, derive
from . import analysis_tools, formula_skills


def _library(root):
    folder = inside(root, "plans/_skills/eligibility")
    for path in sorted(folder.glob("*.json")):
        item = json.loads(inside(folder, path.name).read_bytes())
        if digest(item) != path.stem:
            raise ValueError("Modified local procedure.")
        yield item


def _route(root, project):
    if not project.plan:
        stages = project.route(root)
        if any(s.route_steps for s in stages):
            raise ValueError("A route binding requires a reviewed project.json.")
        return stages, None
    saved = json.loads(inside(root, project.plan).read_bytes())
    if (saved.get("status") != "ready" or saved.get("execution_authorized") is not False
            or saved["request"]["question"] != project.question):
        raise ValueError("Expected a ready advisory plan for this question.")
    route = ResearchRoute.model_validate(saved["route"])
    stages = project.stages
    if not stages:
        required = [i for i, r in enumerate(route.steps, 1) if r.priority == "essential"]
        if len(required) != 1 or len(project.inputs) != 1:
            raise ValueError("Bind essential steps to typed requirements or explicit stages.")
        mode, source = next(iter(project.inputs.items()))
        capability = route.steps[required[0]-1].capability
        # Accept legacy display names only as explicit aliases for declared modes.
        aliases = {"Evidence mapping": "evidence"}
        if mode not in MODES or aliases.get(capability, capability) not in (mode, f"{mode}@1"):
            raise ValueError("Bind essential steps to typed requirements or explicit stages.")
        stages = [Stage(mode=mode, source=source, route_steps=required,
                        reason=route.steps[required[0]-1].rationale,
                        cost=max(1, project.budget) if mode in ("fixed", "adaptive") else 1)]
    bound = set()
    required = {i for i, r in enumerate(route.steps, 1) if r.priority == "essential"}
    for stage in stages:
        for number in stage.route_steps:
            if number in bound or not 1 <= number <= len(route.steps):
                raise ValueError("Invalid or duplicate route step.")
            if stage.optional and number in required:
                raise ValueError("Essential steps cannot be optional.")
            if not set(route.steps[number-1].prerequisites) <= bound:
                raise ValueError("Unsatisfied route prerequisite.")
            bound.add(number)
    if not required <= bound:
        raise ValueError("Bind every essential plan step before approval.")
    if not saved["checks"] or any(c["outcome"] != "covered" for c in saved["checks"]):
        raise ValueError("Resolve all review findings before binding a plan.")
    return stages, {"sha256": sha256_file(inside(root, project.plan)), "route": route.model_dump(),
                    "criteria": saved["criteria"], "checks": saved["checks"]}


def _method_plan(root, project, stages):
    catalog = methods.builtins()
    done = {}
    skills = {}
    steps = []
    spent = 0
    for stage in stages:
        if stage.mode in done or not set(stage.after) <= done.keys():
            raise ValueError("Each mode needs a unique owner and earlier prerequisites.")
        if any(done[k].optional and not stage.optional for k in stage.after):
            raise ValueError("Essential work cannot require an optional step.")
        if stage.requires_direct:
            if "evidence" not in stage.after:
                raise ValueError("A direct comparison requires an earlier evidence artifact.")
            corpus = SCHEMAS["evidence"].model_validate_json(inside(root, done["evidence"].source).read_bytes())
            if stage.requires_direct not in corpus.comparisons:
                raise ValueError("Unknown comparison in evidence gate.")
        if stage.comparison_filter and (stage.mode != "evidence" or not project.examples):
            raise ValueError("A learned filter needs an evidence step and labelled examples.")
        if stage.optional and not stage.reason.strip():
            raise ValueError("Explain the benefit of optional work.")
        if stage.target and stage.mode not in ("fixed", "adaptive"):
            raise ValueError("Only approved campaigns can use remote compute.")
        key = f"{stage.mode}@{stage.skill_version}"
        if stage.mode not in compiler.MODES:
            raise ValueError("Unknown research mode.")
        selected = methods.resolve(catalog, key)
        method = selected[key]
        if not method.owner.strip():
            raise ValueError("Every runnable method requires an accountable owner.")
        skills.update(selected)
        done[stage.mode] = stage
        spent += stage.cost
        source = inside(root, stage.source)
        ops = [method.tool]
        extra = {}
        if stage.mode == "replication" and not source.is_file():
            extra.update(missing_reference=True, dependencies={}, design={"missing":stage.source})
        elif stage.mode in compiler.CUSTOM:
            tools.require(project, ops)
            analysis_tools.adapt(root, project, stage)
            extra["design"] = project.analysis.model_dump()
        elif stage.mode in SCHEMAS:
            data = SCHEMAS[stage.mode].model_validate_json(source.read_bytes())
            if stage.mode == "observational":
                import re
                if re.search(r"\b(?:caused by|caused|proves?|causal effect of|establish causality)\b",
                             " ".join([project.question,project.goal,stage.reason,*project.hypotheses]), re.I):
                    raise ValueError("Clarify a descriptive comparison. Paired rates cannot support causal claims.")
            if stage.mode == "simulation":
                extra["design"] = data.model_dump()
            elif stage.mode == "replication":
                extra["design"] = data.model_dump(exclude={"observations"})
                extra["reference_digest"] = digest(data.model_dump())
                extra["dependencies"] = {f: sha256_file(inside(root,f)) for f in data.required_files
                                         if data.access_granted and inside(root,f).is_file()}
            elif stage.mode == "estimation":
                extra["design"] = {**data.model_dump(exclude={"rows"}), "strata": len(data.rows),
                                   "direction": f"{data.second} minus {data.first}"}
            elif stage.mode == "observational":
                extra["design"] = data.model_dump(exclude={"rows"})
            else:
                extra["design"] = {"comparisons": data.comparisons, "documents": len(data.documents)}
            if stage.comparison_filter and stage.comparison_filter not in data.comparisons:
                raise ValueError("The eligibility filter must name a requested comparison.")
        else:
            ops, extra = tools.campaign_files(root, stage)
        tools.require(project, ops)
        steps.append(dict(stage=stage, owner=method.owner, skills=list(selected), operations=ops,
                          reason=stage.reason or method.purpose, check=method.check,
                          input_type=method.inputs, output_type=method.output, **extra))
    if spent > project.budget:
        raise ValueError("Requested stages exceed the project budget.")
    if set(project.required_skills) - skills.keys():
        raise ValueError("Some required methods are missing. Revise the workflow or request a skill.")
    if project.examples and not any(s.comparison_filter for s in stages):
        raise ValueError("Specify the comparison that needs the local filter.")
    return steps, {k: asdict(m) for k, m in skills.items()}, spent


def compile_plan(root, *, pinned=None, blueprint=None, model=False, partial=False):
    project, assumptions = compiler.bind(root, load(root), blueprint)
    blockers = list(project.decisions_needed)
    decisions = []
    contrasts = compiler.discriminate(project.contrasts)
    blockers.extend(issue for c in contrasts for issue in c["issues"])
    if partial and (project.plan or not project.requirements):
        raise ValueError("Partial scope requires independent typed requirements.")
    if project.requirements:
        project.stages, decisions = compiler.resolve(project, root)
        for item in decisions:
            status = item["status"]
            if status == "protocol_only":
                if item["capability"] == "discrimination@1" and not contrasts:
                    blockers.append("Supply a matched comparison and competing predictions.")
            elif status != "ready_for_planning" and not (partial and (
                    item["needs"] == "evidence" or status in ("requires_development", "requires_adaptation"))):
                if status == "requires_authorization":
                    blockers.append(f"Authorization needed for {item['objective']}. Confirm who can grant access.")
                elif status == "requires_clarification":
                    blockers.append(f"Clarify the comparison and time window for {item['objective']}")
                else:
                    blockers.append(f"{status} · {item['objective']}")
    if project.requirements and not project.stages:
        stages, route = [], None
    else:
        stages, route = _route(root, project)
    if not stages and not (decisions and all(d["status"] == "protocol_only" for d in decisions)):
        blockers.append("No executable stages. Review the design and outstanding requirements.")
    names = ["research.json", *project.references, *project.approved_code, *[s.source for s in stages
             if s.mode != "replication" or inside(root,s.source).is_file()],
             *[s.target for s in stages if s.target]]
    if project.examples:
        names.append(project.examples)
    hashes = {name: sha256_file(inside(root, name)) for name in names}
    steps, skills, cost = _method_plan(root, project, stages)
    for step in steps:
        if step["stage"].mode == "calculation" and not blockers:
            info = formula_skills.develop(root, project, model=model, pinned=pinned is not None)
            if info:
                step.update(info)
            else:
                blockers.append("No verified arithmetic procedure. Review trials and skill round budget.")
                for decision in decisions:
                    if decision["capability"] == "calculation@1":
                        decision["status"] = "requires_development"
            continue
        if step["stage"].mode != "estimation" or blockers:
            continue
        scale = step["design"]["estimand"]
        if pinned is not None:
            package = executable.candidate(root, scale)
            if not package:
                raise ValueError("Missing approved skill.")
            executable.validate(package, scale)
        else:
            outcome = executable.develop(root, project, scale, model=model)
            if outcome["status"] == "blocked":
                blockers.append(outcome["next_action"])
                step["development"] = outcome
                for decision in decisions:
                    if decision["capability"] == "estimation@1" and decision["needs"] == "procedure":
                        decision["status"] = "requires_development"
                continue
            package = executable.candidate(root, scale)
        step["program_digest"] = digest(package)
        step["registration_digest"] = digest(dict(digest=digest(package), origin="local")) if not executable.registered(
            root, scale) else digest(json.loads(inside(executable.folder(root, scale), "registration.json").read_bytes()))
        step["procedure"] = package["id"]
        step["verification_cases"] = len(package["tests"])
    learning = {}
    if project.examples:
        challenge = Challenge.model_validate_json(inside(root, project.examples).read_bytes())
        catalog = list(_library(root)) if pinned is None else [pinned["profile"]]
        profile, history = learn(challenge, project.skill_rounds, catalog)
        if not profile:
            blockers.append("Eligibility skill unresolved. Inspect failed tests or provide a new method.")
        learning = {"profile": profile, "attempts": history if pinned is None else pinned["attempts"]}
    if partial and any(d["status"] not in {"ready_for_planning","protocol_only"} for d in decisions):
        assumptions.append("Partial scope. Deferred requirements remain unresolved and cannot support conclusions.")
    operations = tools.inventory()
    plan = dict(schema_version=2, question=project.question, goal=project.goal, author=project.author,
                blueprint=blueprint, partial=partial, requirements=decisions, assumptions=assumptions,
                contrasts=contrasts,
                protocol=project.protocol, revision=project.revision, hypotheses=project.hypotheses,
                amends=project.amends, amendment_reason=project.amendment_reason,
                constraints=project.constraints, files=hashes, reviewed_plan=route, cost=cost,
                budget=project.budget, permissions=project.allow, restricted=project.restricted,
                steps=[{**s, "stage": s["stage"].model_dump()} for s in steps],
                skills=skills, learning=learning, blockers=blockers, execution_authorized=False,
                tools={op: operations[op] for s in steps for op in s["operations"]},
                environment={"python": sys.version, "platform": platform.system(),
                             **{p: version(p) for p in ("numpy", "scipy", "pydantic", "mlflow", "scikit-learn")}},
                agents=digest(_manifest()), source={p.name: sha256_file(p) for p in Path(__file__).parent.glob("*.py")})
    _validate_public_fields(plan)
    return plan, steps, project


def _validate_public_fields(plan):
    """Redact by omission. Refuse apparent credentials in any manifest field."""
    import re
    secret = re.compile(r"(?i)(?:bearer\s+\S+|(?:token|password|api[_-]?key|secret)\s*[:=]\s*\S+|"
                        r"[a-z]+://[^/\s]+:[^/\s]+@|gh[pousr]_[a-zA-Z0-9]{20,}|-----BEGIN .*PRIVATE KEY)")
    if secret.search(json.dumps(plan, ensure_ascii=False)):
        raise ValueError("Remove credentials from project metadata before saving a plan.")


def directory(root, key):
    if len(key) != 64 or any(c not in "0123456789abcdef" for c in key):
        raise ValueError("Use the full plan digest.")
    return inside(root, f"runs/_workflows/{key}")


def render_plan(plan, key):
    lines = ["# Proposed investigation", "", plan["question"], "", plan["goal"], "",
             f"Protocol · {plan['protocol']} · revision {plan['revision']}",
             f"Cost · {plan['cost']} of {plan['budget']} units",
             "Permissions · " + ", ".join(plan["permissions"]),
             f"Approval digest · `{key}`", "", "[Full specification and input hashes](plan.json)"]
    lines += ["", "Researcher actions · approve, revise or stop. A revised proposal needs a new digest.",
              "Handoffs · use run --limit 1 to inspect one stage at a time."]
    if plan["protocol"] == "confirmatory":
        lines.append("Confirmatory lock · amend the latest digest in a new revision with a written reason.")
    if plan.get("partial"):
        lines += ["", "**Limited scope. Deferred questions remain unanswered.**"]
    if plan["amends"]:
        lines += ["", "Amends " + plan["amends"], plan["amendment_reason"]]
    if any(s.get("program_digest") for s in plan["steps"]):
        lines += ["", "Approval also registers the listed verified procedures for local reuse."]
    for req in plan.get("requirements", []):
        lines += ["", f"- {req['status']} · {req['objective']}", f"  - Proposed check · {req['verification']}"]
    for contrast in plan.get("contrasts", []):
        lines += ["", "## Proposed comparison", "", "```json", json.dumps(contrast, indent=2, sort_keys=True), "```"]
    for label, entries in (("Assumptions to verify", plan.get("assumptions")),
                           ("Hypotheses", plan["hypotheses"]), ("Constraints", plan["constraints"]),
                           ("Decisions needed", plan["blockers"])):
        if entries:
            lines.extend(["", "## " + label, "", *["- " + x for x in entries]])
    for i, item in enumerate(plan["steps"], 1):
        stage = item["stage"]
        priority = "optional" if stage["optional"] else "essential"
        lines.extend(["", f"## {i}. {stage['mode']} ({priority})", "", item["reason"], "",
                      f"- Owner · {item['owner']}", f"- Methods · {', '.join(item['skills'])}",
                      f"- Operations · {', '.join(item['operations'])}", f"- Cost · {stage['cost']}",
                      f"- Input · {stage['source']} ({item['input_type']})",
                      f"- Deliverable · {item['output_type']}", f"- Check · {item['check']}"])
        if stage["mode"] == "observational":
            lines.append("- Paired descriptive analysis only. Exclude incomplete units and check sensitivity.")
        if stage["mode"] == "replication":
            lines.append("- Check the pinned target and tolerance against fresh calculations and dependencies.")
        if stage["requires_direct"]:
            lines.append(f"- Requires direct evidence for {stage['requires_direct']}")
        if "procedure" in item:
            lines.append(f"- {item['procedure']} · {item['verification_cases']} checks · {item['program_digest']}")
        for claim in stage.get("claims", []):
            lines.append(f"- Check {claim['field']} against {claim['value']} ± {claim['tolerance']}")
        if "design" in item:
            lines.extend(["", "```json", json.dumps(item["design"], indent=2, sort_keys=True), "```"])
    if plan["learning"]:
        lines += ["", "## Eligibility review", "", "```json", json.dumps(plan["learning"], indent=2, sort_keys=True), "```"]
    lines += ["", "## Decision", "", "Resolve outstanding questions before approval." if plan["blockers"]
              else "Review the proposed protocol. No execution is available." if not plan["steps"]
              else "Review the exact specification. Approve this version, revise the inputs or stop."]
    return "\n".join(lines) + "\n"


def propose(root, *, blueprint=None, model=False, partial=False):
    plan, _, _ = compile_plan(root, blueprint=blueprint, model=model, partial=partial)
    key = digest(plan)
    path = inside(root, f"runs/_workflows/{key}/plan.json")
    if not path.exists():
        write_new(path, plan)
    elif digest(json.loads(path.read_bytes())) != key:
        raise ValueError("Changed plan on disk.")
    summary = inside(path.parent, "plan.md")
    if not summary.exists():
        with summary.open("x", encoding="utf-8") as stream:
            stream.write(render_plan(plan, key))
    elif summary.read_text(encoding="utf-8") != render_plan(plan, key):
        raise ValueError("Changed plan summary. Verify against plan.json.")
    design_only = not plan["steps"] and not plan["blockers"]
    return {"digest": key, "status": "blocked" if plan["blockers"] else "protocol_only" if design_only else "proposed",
            "summary": str(summary),
            "questions": [x for x in plan["blockers"] if "Clarify" in x],
            "next_action": "Resolve blockers." if plan["blockers"] else
                           "Review protocol only." if design_only else "Review steps, permissions and inputs.",
            "plan": plan}


def _verified(root, key):
    folder = directory(root, key)
    saved = json.loads(inside(folder, "plan.json").read_bytes())
    if digest(saved) != key:
        raise ValueError("Plan was modified.")
    if inside(folder, "plan.md").read_text(encoding="utf-8") != render_plan(saved, key):
        raise ValueError("Changed plan summary.")
    if saved["blockers"]:
        raise ValueError("Resolve open questions before approval.")
    if not saved["steps"]:
        raise ValueError("Protocol only. No executable stages to approve.")
    plan, steps, project = compile_plan(root, pinned=saved["learning"], blueprint=saved.get("blueprint"),
                                        partial=saved.get("partial", False))
    if digest(plan) != key:
        raise ValueError("Inputs or implementation changed. Review a new plan.")
    return folder, plan, steps, project


def _identity(name, author):
    if not name.strip() or name.strip().casefold() == author.strip().casefold():
        raise ValueError("Independent reviewer required.")


def _confirmatory_head(root):
    chain = []
    for entry in inside(root, "runs/_workflows").glob("*/approval.json"):
        record = json.loads(inside(root, entry.relative_to(root)).read_bytes())
        saved = json.loads(inside(directory(root, entry.parent.name), "plan.json").read_bytes())
        if digest(saved) != entry.parent.name or record["digest"] != entry.parent.name:
            raise ValueError("Changed approval history.")
        if saved["protocol"] == "confirmatory":
            chain.append((entry.parent.name, saved))
    parents = {plan.get("amends") for _, plan in chain}
    heads = [(k,p) for k,p in chain if k not in parents]
    if chain and len(heads) != 1:
        raise ValueError("Resolve competing confirmatory revisions.")
    return heads[0] if heads else (None, None)


def _register(root, step):
    if step["stage"]["mode"] == "estimation":
        scale = step["design"]["estimand"]
        package = executable.candidate(root, scale)
        if digest(package) != step["program_digest"]:
            raise ValueError("Changed survey candidate.")
        if not executable.registered(root, scale):
            executable.install(root, scale, package, "local")
    if step["stage"]["mode"] == "calculation":
        base = inside(root, "plans/_skills/executable/formula-" + step["contract"])
        target = inside(base, "skill.json")
        package = json.loads(inside(base, "skill.json" if target.exists() else "candidate.json").read_bytes())
        if digest(package) != step["program_digest"]:
            raise ValueError("Changed formula candidate.")
        if not target.exists():
            write_new(target, package)


def approve(root, key, reviewer, note):
    folder, plan, _, project = _verified(root, key)
    _identity(reviewer, project.author)
    if not note.strip():
        raise ValueError("Explain review of the protocol, scope and checks.")
    _validate_public_fields({"reviewer":reviewer,"note":note})
    if project.protocol == "confirmatory":
        previous, locked = _confirmatory_head(root)
        for file in inside(root,"runs/_workflows").glob("*/approval.json"):
            historical = json.loads(inside(directory(root,file.parent.name),"plan.json").read_bytes())
            if historical["protocol"] == "confirmatory" and historical["revision"] == project.revision:
                raise ValueError("Amend the protocol under a previously unused revision.")
        if (project.amends != previous or (locked and locked["revision"] == project.revision)
                or (locked and (not project.amendment_reason or not project.amendment_reason.strip()))):
            raise ValueError("Amend the latest confirmatory digest with a new revision and written reason.")
    elif project.amends:
        raise ValueError("Only confirmatory plans can amend an existing lock.")
    if inside(folder, "decision.json").exists():
        raise ValueError("Withdrawn plan. Submit a new revision.")
    record = {"digest": key, "reviewer": reviewer, "note": note, "at": datetime.now(timezone.utc).isoformat()}
    write_new(inside(folder, "approval.json"), record)
    for step in plan["steps"]:
        _register(root, step)
    if plan["learning"]:
        profile = plan["learning"]["profile"]
        dest = inside(root, f"plans/_skills/eligibility/{digest(profile)}.json")
        if not dest.exists():
            write_new(dest, profile)
    return record


def _artifacts(folder, steps):
    results = {}
    for step in steps:
        mode = step["stage"].mode
        path = inside(folder, mode + ".json")
        if not path.exists():
            break
        data = json.loads(path.read_bytes())
        receipt = json.loads(inside(folder, mode + ".receipt.json").read_bytes())
        if receipt != {"digest": digest(data), "inputs": digest(results), "plan": folder.name}:
            raise ValueError("Changed workflow artifact.")
        results[mode] = data
    return results


def _audit(folder, step, status):
    # Keep input values, raw rows and exception messages out of operational logs.
    event = {"at": datetime.now(timezone.utc).isoformat(), "mode": step["stage"].mode,
             "operations": step["operations"], "status": status}
    with inside(folder, "operations.jsonl").open("a", encoding="utf-8") as stream:
        stream.write(json.dumps(event) + "\n")


def _execute(root, folder, project, plan, step, results):
    stage = step["stage"]
    if stage.requires_direct:
        decision = results["evidence"]["decisions"].get(stage.requires_direct, {})
        if decision.get("status") != "direct":
            return {"status": "blocked", "next_action": "Obtain direct evidence for the requested comparison."}
    data = None
    if step.get("missing_reference"):
        return {"status":"blocked", "next_action":"Restore authorized reference data and submit a new plan."}
    if stage.mode in SCHEMAS:
        data = SCHEMAS[stage.mode].model_validate_json(inside(root, stage.source).read_bytes())
        if stage.comparison_filter:
            rule = plan["learning"]["profile"]["rule"]
            for row in data.rows:
                if row.comparison == stage.comparison_filter and not accepts(rule, row.attributes):
                    row.verified = False
    result = tools.dispatch(root, project, step, data, inside(folder, "batches"))
    if stage.mode == "observational":
        result["review_scope"] = {"comparison":data.comparisons, "before":data.before, "after":data.after,
                                  "weighting":"equal unit", "missingness":"complete paired units",
                                  "sensitivity":"omit each unit and compare pooled rates",
                                  "interpretation":"descriptive"}
    if stage.mode == "replication" and not step.get("missing_reference"):
        result = {**result, "input_digest":plan["files"][stage.source]}
    if stage.mode == "replication":
        result = {**result, "input_hashes":step["dependencies"], "environment":plan["environment"],
                  "reference_digest":step.get("reference_digest"), "protocol_revision":plan["revision"]}
    if plan["partial"]:
        result = {**result, "deferred": [r["objective"] for r in plan["requirements"]
                                       if r["status"] not in {"ready_for_planning", "protocol_only"}]}
    if stage.claims:
        checks = [_check_claim(result, claim, plan["files"][stage.source]) for claim in stage.claims]
        result["numeric_checks"] = checks
        if any(c["status"] != "verified" for c in checks):
            result.update(calculated_status=result.get("status"), status="blocked",
                          next_action="Resolve rejected numerical claims and submit a revised plan.")
    return result


def _check_claim(result, claim, source):
    value = result
    for key in claim.field:
        if isinstance(value, dict) and isinstance(key, str):
            value = value.get(key)
        elif isinstance(value, list) and isinstance(key, int) and 0 <= key < len(value):
            value = value[key]
        else:
            value = None
            break
    if type(value) not in (int, float) or not math.isfinite(value):
        value = None
    ok = value is not None and abs(value - claim.value) <= claim.tolerance
    # A wide tolerance cannot authorize reversing the sign of a contrast.
    if value is not None and ("difference" in claim.field or "deviation" in claim.field):
        ok = ok and (value > 0) == (claim.value > 0) and (value < 0) == (claim.value < 0)
    return {**claim.model_dump(), "computed": value, "source_sha256": source,
            "status": "verified" if ok else "rejected"}


def decide(root, key, actor, action, note):
    """Record a stop or requested revision, including for a blocked proposal."""
    folder = directory(root, key)
    plan = json.loads(inside(folder, "plan.json").read_bytes())
    if digest(plan) != key or action not in {"stop","revise"} or not note.strip():
        raise ValueError("Select a valid proposal, decision and reason.")
    _validate_public_fields({"researcher":actor,"note":note})
    actor = actor.strip()
    if not actor or actor.casefold() != plan["author"].strip().casefold():
        raise ValueError("Only the named researcher can withdraw a plan.")
    with inside(folder, "active.lock").open("x") as lock:
        try:
            record = dict(digest=key, decision=action, researcher=actor, note=note,
                          at=datetime.now(timezone.utc).isoformat())
            write_new(inside(folder, "decision.json"), record)
        finally:
            lock.close()
            inside(folder, "active.lock").unlink()
    return record


def _check_approval(folder, key, project):
    if inside(folder, "decision.json").exists():
        raise ValueError("Withdrawn plan. Submit a new revision.")
    approval = inside(folder, "approval.json")
    if not approval.exists():
        raise ValueError("Explicit approval required.")
    signed = json.loads(approval.read_bytes())
    if signed.get("digest") != key or not signed.get("note", "").strip() or not signed.get("at"):
        raise ValueError("Approval mismatch.")
    _identity(signed["reviewer"], project.author)
    if project.protocol == "confirmatory" and _confirmatory_head(folder.parents[2])[0] != key:
        raise ValueError("Superseded confirmatory approval.")


def run(root, key, limit=6):
    if limit < 1:
        raise ValueError("Use a positive step limit.")
    folder, plan, steps, project = _verified(root, key)
    _check_approval(folder, key, project)
    lock = inside(folder, "active.lock")
    with lock.open("x"):
        pass
    try:
        _check_approval(folder, key, project)
        results = _artifacts(folder, steps)
        for step in steps[len(results):len(results)+limit]:
            if any(r.get("status") == "blocked" for r in results.values()):
                break
            _verified(root, key)
            _check_approval(folder, key, project)
            mode = step["stage"].mode
            _audit(folder, step, "started")
            try:
                result = _execute(root, folder, project, plan, step, results)
                _verified(root, key)
            except Exception:
                _audit(folder, step, "failed")
                raise
            write_new(inside(folder, mode + ".json"), result)
            write_new(inside(folder, mode + ".receipt.json"),
                      {"digest": digest(result), "inputs": digest(results), "plan": key})
            results[mode] = result
            _audit(folder, step, result.get("status", "completed"))
        status = "awaiting_review" if len(results) == len(steps) else "paused"
        if any(r.get("status") == "blocked" for r in results.values()):
            status = "blocked"
        return {"status": status, "results": list(results), "evidence_digest": digest(results),
                "findings": derive(results)}
    finally:
        lock.unlink()


def review(root, key, reviewer, verdict, note, evidence_digest, *, findings=None):
    folder, plan, steps, project = _verified(root, key)
    _check_approval(folder, key, project)
    _identity(reviewer, project.author)
    results = _artifacts(folder, steps)
    if not note.strip() or verdict not in {"accept", "revise", "reject"}:
        raise ValueError("Supply a verdict and explain the evidence or requested revision.")
    if verdict == "accept":
        import re
        if any("observational" == mode for mode in results) and re.search(
                r"\b(?:caused by|caused|proves?|establishes causality|causal effect of)\b", note, re.I):
            raise ValueError("Reject unsupported causal attribution in a descriptive review.")
    if not results or digest(results) != evidence_digest or not inside(folder, "approval.json").exists():
        raise ValueError("Check the approved evidence digest.")
    _validate_public_fields({"reviewer":reviewer,"note":note})
    if verdict == "accept" and (len(results) != len(steps) or any(r.get("status") == "blocked" for r in results.values())):
        raise ValueError("Incomplete evidence. Request revision.")
    if verdict == "accept" and any(r.get("status") == "discrepancy" for r in results.values()):
        raise ValueError("Resolve the replication discrepancy before acceptance.")
    history = inside(folder, "reviews")
    n = len(list(history.glob("*.json"))) + 1
    if verdict == "accept" and n > 1:
        last = json.loads(inside(history, f"{n-1}.json").read_bytes())
        if last["verdict"] != "accept":
            raise ValueError("Unresolved disagreement. Submit a revised plan before acceptance.")
    verified = derive(results)
    if verdict == "accept":
        check_acceptance(note, verified, findings)
    elif findings is not None:
        raise ValueError("Supply findings only when accepting evidence.")
    history.mkdir(exist_ok=True)
    record = dict(verdict=verdict, reviewer=reviewer, note=note, evidence_digest=evidence_digest,
                  findings=verified if verdict == "accept" else [],
                  at=datetime.now(timezone.utc).isoformat())
    write_new(inside(history, f"{n}.json"), record)
    lines = ["# Research review", "", plan["question"], "", f"Decision · {project.goal}",
             f"Protocol · {project.protocol} · {project.revision}",
             f"Plan · [verified inputs](../plan.json) · {key}", "", "## Evidence"]
    for req in plan["requirements"]:
        if req["status"] != "ready_for_planning":
            lines.append(f"- Outside executed scope · {req['objective']} ({req['status']})")
    lines.extend("- Assumption · " + text for text in plan["assumptions"])
    for mode, result in results.items():
        lines.extend(["", f"### [{mode}](../{mode}.json)"])
        lines.extend([f"- Source · {sha256_file(inside(folder, mode + '.json'))}",
                      f"- Scope · {project.protocol} · {project.revision}",
                      "- Limit · " + _LIMITS[mode]])
        if mode == "replication":
            result = {**result, "reviewer_disposition":verdict}
            lines += [f"- Reviewer disposition · {verdict} by {reviewer}",
                      "", "```json", json.dumps(dict(comparison=result, environment=plan["environment"],
                           inputs=plan["files"], dependencies=plan["steps"][list(results).index(mode)]["dependencies"]),
                           indent=2, sort_keys=True), "```"]
        step = next(s for s in plan["steps"] if s["stage"]["mode"] == mode)
        lines.append(f"- Input digest · {plan['files'].get(step['stage']['source'], 'missing')}")
        if mode in compiler.CUSTOM:
            lines.extend(["", "```json", json.dumps(result, indent=2, sort_keys=True), "```"])
        for check in result.get("numeric_checks", []):
            lines.append(f"- {check['status']} · {check['field']} computed {check['computed']}")
        if mode == "estimation":
            a, b = result["groups"]
            delta = result["difference"]
            lines += [f"- {result['estimand']} · {a} {result['first']['point']:.8g}, {b} {result['second']['point']:.8g}",
                      f"- {b} minus {a} · {delta['point']:.8g}, simultaneous 95% bounds "
                      f"[{delta['low']:.8g}, {delta['high']:.8g}]",
                      f"- Independent recalculation · {result['independent_check']}"]
        for label, item in result.get("decisions", {}).items():
            lines.append(f"- {label} · {item['status']}")
            if mode == "evidence":
                lines.append(f"  - Direct cohorts {item['direct_cohorts']}, indirect cohorts {item['indirect_cohorts']}")
                for row in item["evidence"]:
                    lines.append(f"  - {row['source']} · {row['locator']} · {row['reason']}")
            if mode == "observational" and item.get("status") == "estimated":
                finding = next(f for f in verified if f["mode"] == mode and f.get("direction")
                               and f["field"][1] == label)
                lines.append(f"  - Direction · {finding['direction']}, omission range {item['leave_one_out_range']}, "
                             f"exposure-weighted difference {item['sensitivity']['pooled_difference']:.5g}")
                lines.append(f"  - Mean paired difference {finding['value']} per {finding['unit']} "
                             f"({finding['after']} minus {finding['before']}), "
                             f"95% interval {finding['ci95']}, {item['pairs']} pairs, "
                             f"{item['excluded_units']} excluded units")
            lines.append(f"  - {item['next_action']}")
        if "status" in result:
            lines.append(f"- {result['status']}")
        if result.get("simulated"):
            lines.append("- Simulated estimates only")
            for case in result["scenarios"]:
                lines.append(f"- Effect {case['effect']}, power {case['power']:.4f}, "
                             f"Monte Carlo SE {case['mcse']:.4f}, stop at {case['stop']}")
        if mode == "replication" and "recomputed" in result:
            lines.append(f"- Recomputed {result['recomputed']}, expected {result['reference']}, "
                         f"deviation {result['deviation']}, tolerance {result['tolerance']}, "
                         f"standard error {result['standard_error']}")
        if mode in ("fixed", "adaptive"):
            lines.append(f"- Charter {result['charter_id']}, {result['completed_steps']} new measurements, "
                         f"best objective {result['best_objective']}")
        if "next_action" in result:
            lines.append(f"- {result['next_action']}")
        lines.extend("- " + limitation for limitation in result.get("limitations", []))
    lines += ["", "## Review history"]
    if n > 1:
        lines.append("Earlier objections remain on record. Reconcile them explicitly before relying on findings.")
    for i in range(1, n+1):
        entry = json.loads(inside(history, f"{i}.json").read_bytes())
        lines.extend(["", f"[{entry['verdict']}]({i}.json) by {entry['reviewer']}", entry["note"]])
    lines += ["", "## Next action", "Report only checked findings." if verdict == "accept" else
              "Withhold conclusions. Resolve objections and submit a revised plan."]
    report = inside(history, f"{n}.md")
    with report.open("x", encoding="utf-8") as stream:
        stream.write("\n".join(lines) + "\n")
    return {"verdict": verdict, "report": str(report)}


_LIMITS = {
    "fixed": "Limited to the approved schedule and observations.",
    "adaptive": "Search-selected measurements require independent confirmation.",
    "evidence": "Coverage depends on the supplied records and eligibility decisions.",
    "simulation": "Conditional on the declared data-generating model.",
    "estimation": "Coverage depends on the sampling design.",
    "replication": "Recomputed arithmetic checks the supplied observations only.",
    "observational": "Descriptive paired differences cannot establish causation.",
    "calculation": "Arithmetic checks depend on the reviewed equation and input mapping.",
    "source_audit": "Documentary priority depends on available records."
}

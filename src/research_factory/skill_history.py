"""Derive maturity from accepted artifacts. Import only reviewed arithmetic and synthetic tests."""
import json
from types import SimpleNamespace

from . import executable_skills as skills
from .research_project import Stage, digest, inside, load
from .workflow import _artifacts, _check_approval, _identity
from .workflow_tools import require


def _uses(root, pin):
    """Count one use per distinct set of counts, regardless of labels or revision."""
    runs = inside(root, "runs/_workflows")
    for path in runs.glob("*/reviews/1.json"):
        folder = inside(root, str(path.parents[1].relative_to(root)))
        plan = json.loads(inside(folder, "plan.json").read_bytes())
        if not any(step.get("program_digest") == pin for step in plan.get("steps", [])):
            continue
        if digest(plan) != folder.name or plan["blockers"]:
            raise ValueError("Invalid reviewed plan.")
        _check_approval(folder, folder.name, SimpleNamespace(author=plan["author"], protocol=plan["protocol"]))
        history = inside(folder, "reviews")
        index = len(list(history.glob("*.json")))
        review = json.loads(inside(history, f"{index}.json").read_bytes())
        if review["verdict"] != "accept":
            continue
        _identity(review["reviewer"], plan["author"])
        steps = [dict(stage=Stage.model_validate(s["stage"])) for s in plan["steps"]]
        data = _artifacts(folder, steps)
        if (len(data) != len(steps) or review["evidence_digest"] != digest(data)
                or any(item.get("status") == "blocked" for item in data.values())
                or data["estimation"]["skill"] != pin or data["estimation"]["independent_check"] != "passed"):
            raise ValueError("Invalid skill review evidence.")
        yield data["estimation"]["sample_digest"]


def status(root, scale):
    require(load(root), ["statistics"])
    package = skills.registered(root, scale)
    base = skills.folder(root, scale)
    if not package:
        return dict(id=skills.name(scale), level=int(any(base.glob("attempt-*.json"))), accepted_inputs=0)
    skills.validate(package, scale)
    uses = set(_uses(root, digest(package)))
    origin = json.loads(inside(base, "registration.json").read_bytes())["origin"]
    level = 3 if len(uses) >= 2 else 2
    if (isinstance(origin, dict) and origin["level"] >= 3 and len(set(origin["samples"])) >= 2
            and origin["source"] != digest(str(root.resolve())) and uses.difference(origin["samples"])):
        level = 4
    return dict(id=package["id"], digest=digest(package), level=level, accepted_inputs=len(uses))


def transfer(source, root, scale, reviewer, note):
    """An explicit local review is required even for an already validated skill."""
    if root.resolve() == source.resolve():
        raise ValueError("Select another project.")
    target = load(root)
    require(target, ["statistics"])
    _identity(reviewer, target.author)
    _identity(reviewer, load(source).author)
    if not note.strip():
        raise ValueError("Explain why this skill applies to the receiving project.")
    if skills.registered(root, scale):
        raise ValueError("A skill is already installed.")
    info = status(source, scale)
    if info["level"] < 2:
        raise ValueError("Only verified skills can be transferred.")
    package = skills.registered(source, scale)
    if digest(package) != info["digest"]:
        raise ValueError("Source changed during transfer.")
    samples = set(_uses(source, info["digest"]))
    origin = dict(reviewer=reviewer, note=note, source=digest(str(source.resolve())),
                  level=3 if len(samples) >= 2 else 2, samples=sorted(samples))
    skills.install(root, scale, package, origin)
    return status(root, scale)

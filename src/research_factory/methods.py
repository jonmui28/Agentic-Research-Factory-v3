"""Versioned procedures. The four original IDs remain wire-compatible with saved plans."""
from dataclasses import dataclass

from .model_roles import load_role
from .role_contracts import SkillProfile, SpecialistInput


@dataclass(frozen=True)
class Method:
    name: str
    purpose: str
    procedure: str
    check: str
    inputs: str
    output: str
    tool: str
    owner: str = "results_analyst"
    requires: tuple[str, ...] = ()
    version: int = 1

    @property
    def key(self):
        return f"{self.name}@{self.version}"


def registry(methods):
    result = {}
    for m in methods:
        if m.key in result or m.version < 1 or not all(
                s.strip() for s in (m.name, m.purpose, m.procedure, m.check, m.inputs, m.output, m.tool)):
            raise ValueError(f"Invalid or conflicting method {m.key}")
        if m.owner not in {"results_analyst", "experimental_designer", "measurement_integrator"}:
            raise ValueError("A method needs an accountable agent.")
        result[m.key] = m
    for key in result:
        resolve(result, key)
    return result


def resolve(catalog, key, chain=()):
    if key in chain or key not in catalog:
        raise ValueError(f"Circular or unknown skill {key}")
    method = catalog[key]
    items = {}
    for dep in method.requires:
        items.update(resolve(catalog, dep, (*chain, key)))
    items[key] = method
    return items


# Keep the exact original Markdown in the historical agent lock. Read it as
# method content and dispatch every consultation to one general role.
CHECKS = {
    "evidence_synthesis": "Fail if duplicate cohorts inflate counts or a pooled outcome answers a narrower contrast.",
    "dataset_feasibility": "Fail if a required variable or linkage permission is missing.",
    "observational_methods": "Fail if denominators, time windows or within-unit dependence are unresolved.",
    "policy_replay": "Fail if budgets, starting information or evaluation groups differ between arms.",
}


def advisory(name):
    role = load_role(name)
    title, procedure = role.instructions.split("\n", 1)
    return Method(name, title.removeprefix("# "), procedure.strip(), CHECKS[name],
                  "specialist-input.v1", "specialist-advice.v1", "consult",
                  "experimental_designer", version=role.metadata.version)


def consult(name, payload, run_role, *args):
    if name not in CHECKS:
        return run_role(name, payload, *args)
    item = advisory(name)
    data = SpecialistInput.model_validate(payload)
    if data.assignment.role != name:
        raise ValueError("Skill assignment mismatch.")
    profile = SkillProfile(role=f"local_builtin_{name}", capability=item.purpose,
                           procedure=[item.procedure], verification=item.check)
    return run_role("project_specialist", {**payload, "profile": profile.model_dump()}, *args)


def builtins():
    methods = [advisory(name) for name in CHECKS]
    methods.extend([
        Method("calculation", "Develop a constrained numerical calculation",
               "Adapt named inputs and compose a bounded arithmetic procedure.",
               "Verify synthetic trials and independently recalculate results.", "numeric", "analysis", "statistics"),
        Method("source_audit", "Check direct and dependent documentary evidence",
               "Bind excerpts to source identifiers, dates and locators.",
               "Verify quotations and dependencies. Preserve missing records.", "records", "audit", "screen"),
        Method("estimation", "Estimate a stratified binary contrast", "Run the verified population expansion.",
               "Recompute the estimates and simultaneous bounds independently.", "survey", "contrast", "statistics"),
        Method("discrimination", "Choose an experiment separating rival explanations",
               "Compare predictions under a single change with matched controls.",
               "Reject unresolved predictions and confounded changes.", "contrasts", "design", "design",
               "experimental_designer"),
        Method("fixed", "Execute a predetermined matrix", "Follow the approved schedule.",
               "Verify trial identities and budget.", "charter", "campaign", "campaign", "measurement_integrator"),
        Method("adaptive", "Optimize under a budget", "Condition the policy on observed results.",
               "Check the budget and stop reason.", "charter", "campaign", "campaign", "measurement_integrator"),
        Method("evidence", "Review supplied evidence", "Screen and group verified extractions by comparison.",
               "Check source locators and cohort overlap.", "corpus", "coverage", "screen",
               requires=("evidence_synthesis@1",)),
        Method("observational", "Estimate paired differences", "Aggregate periods by independent unit.",
               "Check eligibility and uncertainty.", "panel", "estimates", "statistics",
               requires=("dataset_feasibility@1", "observational_methods@1")),
        Method("simulation", "Estimate power", "Simulate a specified normal mean test.",
               "Check precision and failed replicates.", "scenarios", "power", "statistics"),
        Method("replication", "Recompute a published mean", "Recalculate from authorized observations.",
               "Compare to frozen tolerance.", "reference", "comparison", "statistics"),
    ])
    return registry(methods)

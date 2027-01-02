"""Conservative offline binding from a decision and project-owned input files."""
import re

from pydantic import ValidationError

from .research_project import Stage, inside
from .workflow_science import SCHEMAS


# A question must express an objective. File shape alone cannot authorize a method.
_INTENTS = {
    "replication": r"\b(?:mean|average|recalculate|recheck|verify the reported)\b",
    "observational": r"\b(?:before\s+(?:and|versus|vs\.?)\s+after|change in (?:the )?rates?|"
                     r"rates? (?:change|differ|rise|fall)|per (?:day|hour|week|mile|unit))\b",
    "simulation": r"\b(?:chance|probability|likelihood) of detecting\b|\bhow likely .{0,40}detect\b",
    "evidence": r"\b(?:reports?|records?|sources?|studies|documents?)\b.{0,85}"
                r"\b(?:directly|support|document|cover|qualify|eligible|address|report)\b",
    "estimation": r"\b(?:share|proportion|percentage|total)\b.{0,90}\b(?:change|differ|between|versus|vs)\b",
}


def _bind(root, project, mode):
    candidates = []
    for filename in dict.fromkeys(project.inputs.values()):
        path = inside(root, filename)
        if not path.is_file() or path.suffix.lower() != ".json":
            continue
        try:
            record = SCHEMAS[mode].model_validate_json(path.read_bytes())
        except ValidationError:
            continue
        candidates.append((filename, record))
    if len(candidates) != 1:
        raise ValueError(f"Clarify which input supplies {mode}. Provide one compatible record or bind the steps explicitly.")
    return candidates[0]


def infer(root, project, text, modes):
    """Return a proposal only for an unambiguous local calculation or a supported gate."""
    intents = {name for name, pattern in _INTENTS.items() if re.search(pattern, text)}
    intents.update(modes)
    if re.search(r"\b(?:caus(?:e|ed|al|ality)|attributable to|predict|forecast)\b", text):
        raise ValueError("Clarify the design and assumptions before attributing a cause or predicting an outcome.")
    if re.search(r"\b(?:never|not|without|unless|instead of|rather than|do no|avoid|except|or)\b", text):
        raise ValueError("Clarify the intended work, exclusions and alternatives before planning.")
    gated = (intents == {"evidence", "replication"} and
             re.search(r"\b(?:mean|average)\b.{0,100}\bonly if\b.{0,140}\bdirect(?:ly)?\b", text))
    if not gated and (len(intents) != 1 or re.search(r"\b(?:only if|provided that|conditional on)\b", text)):
        raise ValueError("Clarify the decision, necessary comparisons and order of any dependent work.")
    steps = []
    comparison = None
    for mode in (["evidence", "replication"] if gated else sorted(intents)):
        if mode not in SCHEMAS:
            raise ValueError("Clarify the measurement protocol and explicitly bind the campaign.")
        filename, data = _bind(root, project, mode)
        step = Stage(mode=mode, source=filename, reason=f"The question and supplied records support {mode}.")
        if mode == "evidence" and (project.examples or gated):
            if len(data.comparisons) != 1:
                raise ValueError("Clarify which single comparison controls eligibility or releases the next step.")
            comparison = data.comparisons[0]
            if project.examples:
                step.comparison_filter = comparison
                step.reason = "Verify eligibility against labelled examples before counting independent sources."
        if gated and mode == "replication":
            step.after = ["evidence"]
            step.requires_direct = comparison
            step.reason = "Check the reported mean only after direct coverage has been established."
        if mode == "estimation":
            step.reason = "Verify a project-local estimator against reference cases before comparing samples."
        steps.append(step)
    return steps

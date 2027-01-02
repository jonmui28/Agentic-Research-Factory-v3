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


_CONTRAST = re.compile(
    r"\b(?:change[ds]?|shift|difference|different|differ|compare|comparing|compared|"
    r"more|fewer|less|higher|lower|increase|decrease|rise|fall|fell|drop|rose|gap|versus|vs)\b"
)
_PER_GROUP = re.compile(r"\b(?:per|out of|for (?:each|every))\s+(?:a |one )?(?:hundred|100)\b")
_EXPOSURE = re.compile(
    r"\b(?:relative to|adjusted for|in relation to|taking into account|"
    r"allowing for|accounting for|normalized by|normalised by)\b"
)
_WEIGHT = re.compile(r"\b(?:equally|the same weight|equal (?:weight|influence)|as much as)\b")
_WINDOW = re.compile(r"\b(?:windows?|periods?|seasons?|extracts?|date ranges?|time frames?)\b")


def _decision_types(text, modes):
    """Compare requested quantities before considering which files we can use."""
    intents = {name for name, pattern in _INTENTS.items() if re.search(pattern, text)}
    intents.update(modes)
    comparison = _CONTRAST.search(text)
    share = _PER_GROUP.search(text) or re.search(r"\b(?:percentage points?|fractions?)\b", text)
    if comparison and "observational" not in intents and share:
        intents.add("estimation")
    # Relative to a comparator is also used for survey shares. Reserve
    # exposure adjustment for a rate question with no explicit share objective.
    if comparison and "estimation" not in intents and _EXPOSURE.search(text):
        intents.add("observational")
    # A numerical check needs both a reported quantity and a verification
    # objective. The reference schema supplies the calculation convention.
    if (re.search(r"\b(?:accurate|accuracy|correct|agrees?|consistent|within|tolerance)\b", text)
            and re.search(r"\b(?:convention|protocol|readings?|measurements?|observations?)\b", text)
            and re.search(r"\b(?:stated|reported|quoted|published|recorded|lists?|figure|entry|value)\b", text)):
        intents.add("replication")
    return intents


def check_scope(text):
    if re.search(r"\b(?:caus(?:e|ed|al|ality)|attributable to|predict|forecast)\b", text):
        raise ValueError("Clarify the descriptive comparison. Attribution of a cause or prediction of an outcome "
                         "requires a separate design and assumptions.")
    if re.search(r"\b(?:never|not|without|unless|instead of|rather than|do no|avoid|except|or)\b", text):
        raise ValueError("Clarify the intended work, exclusions and alternatives before planning.")
    if re.search(r"\b(?:median|mode of|quantiles?|percentiles?|trimmed mean|geometric mean|weighted mean)\b", text):
        raise ValueError("Clarify the required summary. The supplied check uses an arithmetic mean. "
                         "A median, percentile or another weighting needs a different procedure.")


def _purpose(mode, record, text):
    """Explain the contrast that approval will lock and stop on incompatible objectives."""
    if mode == "estimation":
        # Equal weights can refer to individual observations or to whole
        # strata. Group-level weighting changes the population contrast.
        strata = r"(?:groups?|departments?|strata|stratum|districts?|sites?|clusters?|regions?|centres?|centers?)"
        grouped = re.search(rf"\b{strata}\b.{{0,48}}{_WEIGHT.pattern}|\bequal(?:ly)? weight(?:ed)? "
                            rf"(?:to |for )?(?:each |every |all )?{strata}\b", text)
        if grouped or re.search(r"\b(?:unweighted|equally weighted strata)\b", text):
            raise ValueError("Clarify the weighting. Should each person count equally or should each group "
                             "have equal weight? The supplied design uses population weights.")
        if re.search(r"\b(?:odds ratios?|risk ratios?|relative risk|relative change|percent change|percentage change)\b", text):
            raise ValueError("Clarify whether a difference in shares is suitable. A ratio needs a separate analysis.")
        share_requested = _PER_GROUP.search(text) or re.search(r"\b(?:shares?|proportions?|percentages?)\b", text)
        if share_requested and record.estimand != "share":
            raise ValueError("Clarify whether to compare totals or shares per hundred before proceeding.")
        return (f"Compare the population-weighted {record.estimand} for {record.second} minus {record.first}. "
                "Check the local estimator against reference values before comparing groups.")
    if mode == "observational":
        if _PER_GROUP.search(text):
            raise ValueError("Clarify the exposure scale. Are you comparing events per unit of exposure or group shares?")
        if re.search(r"\b(?:pool(?:ed|ing)?|combined totals?|aggregate rates?|exposure.weighted|"
                     r"relative change|rate ratio|percentage change|percent change)\b", text):
            raise ValueError("Clarify the comparison. Do you want a pooled rate, a ratio or an equally weighted change "
                             "across matched units? This procedure estimates the latter.")
        return (f"Compare events per {record.exposure_unit} in {record.after} minus {record.before}. "
                "Give complete pairs equal weight and check sensitivity to pooled exposure.")
    if mode == "replication":
        return ("Check the supplied reference and tolerance against the arithmetic mean of the original "
                "observations. Confirm the protocol and reporting window before approval.")
    return None


# Phrasing here describes the decision a researcher can resolve, even when
# the project contains several valid but incompatible kinds of record.
_DECISIONS = {
    "estimation": "a population share or total for two groups",
    "observational": "the change in events per exposure across matched units",
    "replication": "a reported arithmetic mean",
    "simulation": "the probability of detecting a change",
    "evidence": "direct coverage in the supplied sources",
}


def _ask_input(mode, candidates):
    if not candidates:
        raise ValueError(f"Clarify which input supplies {_DECISIONS[mode]}. Provide one compatible local record.")
    if mode == "replication":
        versions = sorted({record.source_version for _, record in candidates})
        names = [v for v in versions if re.fullmatch(r"[\w .,\-/]{1,64}", v)]
        if len(names) == len(candidates) and len(names) <= 5:
            choices = " or ".join(f"‘{v}’" for v in names)
            raise ValueError(f"Clarify which input period or version to use. Should the calculation cover {choices}?")
    raise ValueError(f"Clarify which of the {len(candidates)} compatible inputs to use for {_DECISIONS[mode]}. "
                     "Select one record in the project inputs or explicitly bind the steps.")


def _compatible(root, project, modes):
    """Validate against plausible local contracts, reading each supplied file once."""
    matches = {mode: [] for mode in modes}
    for filename in dict.fromkeys(project.inputs.values()):
        path = inside(root, filename)
        if not path.is_file() or path.suffix.lower() != ".json":
            continue
        content = path.read_bytes()
        for mode in modes:
            try:
                record = SCHEMAS[mode].model_validate_json(content)
            except ValidationError:
                continue
            matches[mode].append((filename, record))
    return matches


def infer(root, project, text, modes):
    """Only prepare a plan when the decision and the input contracts agree."""
    check_scope(text)
    intents = _decision_types(text, modes)
    if not intents:
        # Metadata alone may prompt a question but never choose an operation.
        matches = _compatible(root, project, _DECISIONS)
        if _WINDOW.search(text) and len(matches["replication"]) > 1:
            _ask_input("replication", matches["replication"])
        choices = [description for mode, description in _DECISIONS.items() if matches[mode]]
        if choices and len(choices) <= 3:
            raise ValueError("Clarify the decision. Do you want to check " + " or ".join(choices)
                             + "? State the comparison or specify another objective.")
        raise ValueError("Clarify the quantity to check, the groups or periods to compare, and the decision it informs.")
    gated = (intents == {"evidence", "replication"} and
             re.search(r"\b(?:mean|average)\b.{0,100}\bonly if\b.{0,140}\bdirect(?:ly)?\b", text))
    if not gated and len(intents) > 1:
        objectives = [_DECISIONS.get(i, i) for i in sorted(intents)]
        raise ValueError("Clarify which result should come first. The brief asks about "
                         + " and ".join(objectives) + ". If both are needed, specify their order.")
    if not gated and re.search(r"\b(?:only if|provided that|conditional on)\b", text):
        raise ValueError("Clarify the decision, necessary comparisons and order of any dependent work.")
    steps = []
    comparison = None
    ordered = ["evidence", "replication"] if gated else sorted(intents)
    if not intents <= SCHEMAS.keys():
        raise ValueError("Clarify the measurement protocol and explicitly bind the campaign.")
    matches = _compatible(root, project, ordered)
    for mode in ordered:
        if len(matches[mode]) != 1:
            _ask_input(mode, matches[mode])
        filename, data = matches[mode][0]
        reason = _purpose(mode, data, text) or f"The question and supplied records support {mode}."
        step = Stage(mode=mode, source=filename, reason=reason)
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
        steps.append(step)
    return steps

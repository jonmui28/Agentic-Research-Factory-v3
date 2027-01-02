"""Narrow, auditable statistical procedures with explicit input contracts."""
import json
import math
import tempfile
import sys
from fractions import Fraction
from .approval import sha256_file
from collections import defaultdict
from pathlib import Path
from statistics import fmean, NormalDist, stdev
from typing import Literal

import numpy as np
from pydantic import Field, model_validator
from scipy.stats import t

from .literature_history import SourceLedger
from .capability_contracts import Survey
from .research_project import digest, inside, write_new
from .role_contracts import Contract, ForecastText, LiteratureDocument


class Extraction(Contract):
    source: ForecastText
    locator: ForecastText
    cohort: ForecastText
    comparison: ForecastText
    population: ForecastText
    window: ForecastText
    denominator: float = Field(gt=0)
    estimate: float
    uncertainty: str | None = None
    direct: bool
    verified: bool
    reason: ForecastText
    attributes: dict[str, str] = Field(default_factory=dict)


class Document(LiteratureDocument):
    published: str | None = None
    version_date: str | None = None
    date_source: str | None = None


class Corpus(Contract):
    comparisons: list[ForecastText] = Field(min_length=1)
    documents: list[Document]
    rows: list[Extraction]
    policy: dict | None = None
    queries: list[str] = Field(default_factory=list)


def synthesize(data):
    """Summarize coverage only. A pooled row never substitutes for a narrower contrast."""
    docs = [d.model_dump(exclude_none=True) for d in data.documents]
    if len({d.url for d in data.documents}) != len(docs):
        raise ValueError("Duplicate source URL.")
    ledger = SourceLedger(data.policy, docs, data.queries)
    decisions = {}
    for key in data.comparisons:
        matched = [r for r in data.rows if r.comparison == key and r.verified and r.source in ledger.by_url]
        direct = {r.cohort for r in matched if r.direct}
        indirect = {r.cohort for r in matched} - direct
        decisions[key] = dict(status="direct" if direct else "insufficient_evidence",
                              direct_cohorts=len(direct), indirect_cohorts=len(indirect),
                              evidence=[r.model_dump(exclude={"attributes"}) for r in matched],
                              next_action="Review bias and comparability." if direct else
                                          "Obtain a verified extraction for this exact comparison.")
    return {"decisions": decisions, "limitations": ["Coverage only. No pooled effect or causal inference."],
            "ledger": [{"digest": digest(d), "eligible": d["url"] in ledger.by_url} for d in docs],
            "excluded": sum(not r.verified or r.comparison not in decisions or r.source not in ledger.by_url
                            for r in data.rows)}


class Observation(Contract):
    unit: ForecastText
    comparison: ForecastText
    period: Literal["before", "after"]
    events: int | None = Field(ge=0)
    exposure: float | None = Field(ge=0)


class Panel(Contract):
    comparisons: list[ForecastText] = Field(min_length=1)
    before: ForecastText
    after: ForecastText
    exposure_unit: ForecastText
    confounders: list[ForecastText]
    rows: list[Observation]
    estimand: Literal["paired_rate_difference"] = "paired_rate_difference"
    interpretation: Literal["descriptive"] = "descriptive"

    @model_validator(mode="after")
    def distinct(self):
        if (self.before.casefold() == self.after.casefold() or
                any(w.casefold() in {"unknown","unspecified","unclear","tbd","?"} for w in (self.before,self.after))):
            raise ValueError("Clarify distinct observation windows with the researcher.")
        if len(set(self.comparisons)) != len(self.comparisons):
            raise ValueError("Specify distinct comparisons.")
        return self


def analyze(data):
    results = {}
    for key in data.comparisons:
        groups = defaultdict(lambda: defaultdict(list))
        for r in data.rows:
            if r.comparison == key:
                groups[r.unit][r.period].append(r)
        pairs = []
        totals = {p: {"events": 0, "exposure": 0.0} for p in ("before", "after")}
        exclusions = defaultdict(int)
        for periods in groups.values():
            if len(periods) != 2:
                exclusions["missing_window"] += 1
                continue
            if any(r.events is None or not r.exposure for rows in periods.values() for r in rows):
                exclusions["missing_count_or_exposure"] += 1
                continue
            rates = {}
            for p, rows in periods.items():
                count = sum(r.events for r in rows)
                duration = math.fsum(r.exposure for r in rows)
                totals[p]["events"] += count
                totals[p]["exposure"] += duration
                rates[p] = count / duration
            pairs.append(rates["after"] - rates["before"])
        n = len(pairs)
        result = results[key] = dict(pairs=n, excluded_units=len(groups)-n, totals=totals, exclusions=dict(exclusions),
                                     status="insufficient_evidence", next_action="Obtain complete paired exposures.")
        if n >= 2:
            diff = fmean(pairs)
            half = float(t.ppf(.975, n-1)) * stdev(pairs) / math.sqrt(n)
            result.update(status="estimated", difference=diff, ci95=[diff-half, diff+half],
                          direction="increase" if diff-half > 0 else "decrease" if diff+half < 0 else "unresolved",
                          sensitivity={"pooled_difference": totals["after"]["events"]/totals["after"]["exposure"]
                                       - totals["before"]["events"]/totals["before"]["exposure"]},
                          leave_one_out_range=[(sum(pairs)-max(pairs))/(n-1), (sum(pairs)-min(pairs))/(n-1)],
                          next_action="Check confounding and sensitivity to excluded units.")
    return {"decisions": results, "unadjusted_confounders": data.confounders,
            "unit": data.exposure_unit, "windows": [data.before, data.after],
            "limitations": ["Descriptive association only. No causal interpretation.",
                            "Equal unit weights. Complete pairs only. Independent units and approximately normal differences assumed."]}


class Scenarios(Contract):
    effects: list[float] = Field(min_length=1, max_length=30)
    sample_size: int = Field(ge=1, le=10000000)
    seed: int = Field(ge=0, le=2**32-1)
    replicates: int = Field(ge=1, le=1000000)
    alpha: float = Field(default=.05, gt=0, lt=1)
    precision: float = Field(default=.01, gt=0, lt=1)
    model: Literal["normal_known_unit_sd"] = "normal_known_unit_sd"


def simulate(data, checkpoint):
    """Exact sampling distribution of a normal sample mean. Stable streams per batch."""
    checkpoint.mkdir(parents=True, exist_ok=True)
    critical = NormalDist().inv_cdf(1-data.alpha/2)
    results = []
    for i, effect in enumerate(data.effects):
        hits = done = failed = 0
        center = effect * math.sqrt(data.sample_size)
        if not math.isfinite(center):
            raise ValueError("Non-finite simulation scenario.")
        for start in range(0, data.replicates, 1000):
            count = min(1000, data.replicates-start)
            seed = [data.seed, i, start]
            path = inside(checkpoint, f"{i}-{start}.json")
            if path.exists():
                saved = json.loads(path.read_bytes())
                batch = saved["batch"]
                if (batch["seed"] != seed or batch["n"] != count
                        or saved["digest"] != digest([data.model_dump(), batch])):
                    raise ValueError("Changed simulation checkpoint.")
            else:
                rng = np.random.default_rng(seed)
                z = rng.normal(center, 1, count)
                ok = np.isfinite(z)
                batch = dict(simulated=True, seed=seed, n=count, failed=int((~ok).sum()),
                             hits=int((ok & (np.abs(z) > critical)).sum()))
                write_new(path, {"batch": batch, "digest": digest([data.model_dump(), batch])})
            hits += batch["hits"]
            failed += batch["failed"]
            done += count - batch["failed"]
            # Conservative worst-case Monte Carlo standard error.
            if done and .5 / math.sqrt(done) <= data.precision:
                break
        if not done:
            raise ValueError("No valid simulation replicates.")
        power = hits / done
        results.append(dict(effect=effect, power=power, replicates=done, failed=failed,
                            mcse=math.sqrt(power*(1-power)/done), mcse_bound=.5/math.sqrt(done),
                            stop="precision" if .5/math.sqrt(done) <= data.precision else "budget"))
    return {"simulated": True, "scenarios": results,
            "limitations": ["Simulated two-sided z test with known unit SD. No observed evidence."]}


class Reference(Contract):
    required_files: list[ForecastText] = Field(default_factory=list)
    access_granted: bool = True
    source_version: ForecastText = "supplied snapshot"
    target: float
    tolerance: float = Field(ge=0)
    observations: list[float] | None = None
    protocol: Literal["arithmetic_mean"] = "arithmetic_mean"


def replicate(data, parent):
    if not data.access_granted:
        return {"status": "blocked", "next_action": "Obtain permission for the original evidence."}
    if not data.observations:
        return {"status": "blocked", "next_action": "Supply authorized original observations."}
    with tempfile.TemporaryDirectory(dir=parent) as temp:
        path = Path(temp) / "observations.json"
        write_new(path, data.observations)
        observed = fmean(json.loads(path.read_bytes()))
    independent = float(sum(map(Fraction.from_float, data.observations))/len(data.observations))
    if not math.isclose(independent, observed, abs_tol=1e-12, rel_tol=1e-12):
        raise ValueError("Independent replication disagreement.")
    delta = observed - data.target
    return dict(status="match" if abs(delta) <= data.tolerance else "discrepancy",
                protocol=data.protocol, source_version=data.source_version, python=sys.version,
                implementation=sha256_file(Path(__file__)), sample_size=len(data.observations),
                observations_digest=digest(data.observations), independent_mean=independent,
                independent_check="passed", reviewer_disposition="pending",
                reference=data.target, recomputed=observed, deviation=delta, tolerance=data.tolerance,
                standard_error=stdev(data.observations)/math.sqrt(len(data.observations))
                if len(data.observations) > 1 else None,
                limitations=["Arithmetic mean only. Verify the protocol and sample independently."])


SCHEMAS = {"evidence": Corpus, "observational": Panel, "simulation": Scenarios, "replication": Reference,
           "estimation": Survey}

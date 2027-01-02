"""Adapt project files to bounded calculations and independently check final answers."""
from fractions import Fraction
from itertools import product
import json
import math
import re

import numpy as np

from . import formula_skills as fs
from .research_project import inside


def select(data, path):
    if path == "$":
        return data
    for key in path.removeprefix("$.").split("."):
        if isinstance(data, dict) and key in data:
            data = data[key]
        elif isinstance(data, list) and key.isdecimal() and int(key) < len(data):
            data = data[int(key)]
        else:
            raise ValueError(f"Missing field or index {path}.")
    return data


def number(x):
    if type(x) not in (float,int) or not -1e12 <= x <= 1e12:
        raise ValueError("Expected a bounded, finite numeric observation.")
    return x


def vector(row, minimum, maximum):
    if not isinstance(row, list) or not minimum <= len(row) <= maximum:
        raise ValueError("Unexpected vector length.")
    return [number(x) for x in row]


def audit_sources(data, spec, context):
    if not isinstance(data, list) or not all(isinstance(v, str) for v in data):
        raise ValueError("Supply a source identifier list.")
    ids = [r.identifier for r in spec.citations]
    if len(set(ids)) != len(ids) or sorted(ids) != sorted(data):
        raise ValueError("Citations must cover every source exactly once.")
    seen = set()
    direct = []
    for row in spec.citations:
        # Anchor the excerpt to a record header, not just a bag of source IDs.
        header = re.compile(r"(?<!\w)" + re.escape(row.identifier) + r"(?=\s*[,:(])")
        before, sep, _ = context.partition(row.quote)
        if not sep or context.count(row.quote) != 1 or len(row.quote.strip()) < 8:
            raise ValueError("Missing or ambiguous source excerpt.")
        headers = list(header.finditer(before))
        if not headers:
            raise ValueError("Missing source header.")
        text = before[headers[-1].start():]
        if len(text)>500 or row.date not in text or row.locator not in text:
            raise ValueError("Date or locator is not grounded in the source header.")
        if any(re.search(r"(?<!\w)"+re.escape(other)+r"(?=\s*[,:(])", text)
               for other in ids if other != row.identifier):
            raise ValueError("Excerpt belongs to another source.")
        if (row.relation == "dependent") != bool(row.cites) or not set(row.cites) <= seen:
            raise ValueError("Citations need an earlier source and a consistent relationship.")
        if row.relation == "supports":
            direct.append(row)
        seen.add(row.identifier)
    if not direct:
        raise ValueError("No direct observation of the requested event.")
    return dict(status="documented", earliest_documentation=direct[0].date, source=direct[0].identifier,
                actual_first="unresolved", citations=[c.model_dump() for c in spec.citations],
                limitations=spec.gaps+["Review chronological order and the interpretation of every quotation."])


def adapt(root, project, stage):
    spec = project.analysis
    if spec is None or (stage.mode == "source_audit") != (spec.kind == "sources"):
        raise ValueError("Missing or incompatible analysis specification.")
    path = inside(root, stage.source)
    if path.stat().st_size > 1_000_000:
        raise ValueError("Analysis source exceeds the size limit.")
    data = json.loads(path.read_bytes())
    if spec.kind == "sources":
        return audit_sources(data, spec, project.context)
    if spec.kind == "formula":
        fs.parse(*fs.contract(spec))
        return [number(select(data, p)) for p in spec.paths]
    if spec.kind == "allocation":
        fs.parse(*fs.contract(spec))
        weights = vector(select(data, spec.weights), 1, 12)
        costs = vector(select(data, spec.costs), len(weights), len(weights))
        limit = number(select(data, spec.budget))
        if (min(costs) <= 0 or sum(costs)*spec.minimum > limit or spec.maximum < spec.minimum
                or (spec.maximum-spec.minimum+1)**len(weights) > 100000):
            raise ValueError("Infeasible or oversized search.")
        return weights, costs, limit
    if spec.kind == "spectrum":
        values = vector(select(data, spec.series), 6, 256)
        if len(set(values)) < 2 or not spec.shortest <= spec.longest <= len(values):
            raise ValueError("Check period limits and signal variation.")
        lo, hi = math.ceil(len(values)/spec.longest), math.floor(len(values)/spec.shortest)
        if lo > hi:
            raise ValueError("No admissible frequency.")
        return values, lo, hi
    raw = select(data, spec.observations)
    if not isinstance(raw, list) or not 3 <= len(raw) <= 128:
        raise ValueError("Need 3 to 128 spatial samples.")
    points = [vector(r,3,3) for r in raw]
    if len({(x,y) for x,y,_ in points}) != len(points) or len({p.label for p in spec.predict}) != len(spec.predict):
        raise ValueError("Repeated sites or labels.")
    for p in spec.predict:
        number(p.x)
        number(p.y)
    return points


def allocation(spec, data, program):
    weights, costs, budget = data
    choices = range(spec.minimum, spec.maximum+1)
    rows = [[w,x] for w in weights for x in choices]
    computed = fs.evaluate(program, rows)
    tree, = fs.parse(*fs.contract(spec))
    exact = [[fs.reference(tree,row)] for row in rows]
    fs.compare(computed, exact)
    terms = np.array(computed).reshape(len(weights), -1)
    grid = np.array(list(product(choices, repeat=len(weights))))
    cost = grid @ np.array(costs)
    feasible = grid[cost <= budget]
    if not len(feasible):
        raise ValueError("No feasible allocation.")
    scores = terms[np.arange(len(weights)), feasible-spec.minimum].sum(axis=1)
    best = int(scores.argmin())
    chosen = feasible[best].tolist()
    # Separate exhaustive exact-rational check, including feasibility.
    def valid(row):
        return sum(Fraction(str(c))*n for c,n in zip(costs,row)) <= Fraction(str(budget))
    def objective(row):
        return sum(exact[i*len(choices)+n-spec.minimum][0] for i,n in enumerate(row))
    minimum = min(objective(r) for r in product(choices, repeat=len(weights)) if valid(r))
    if not valid(chosen) or objective(chosen) != minimum:
        raise ValueError("Independent optimality check failed.")
    return dict(allocation=chosen, cost=sum(c*n for c,n in zip(costs,chosen)), objective=float(minimum),
                feasible=len(feasible), optimal=True)


def spectrum(data, program):
    values, lo, hi = data
    x = np.array(values)-np.mean(values)
    n = len(x)
    rng = np.random.default_rng(1094)
    samples = np.stack([x]+[rng.permutation(x) for _ in range(1999)])
    fft = np.fft.rfft(samples)[:,lo:hi+1]
    actual = fs.evaluate(program, [[float(z.real),float(z.imag)] for z in fft[0]])
    power = np.array(actual).ravel()
    maxima = (abs(fft)**2).max(axis=1)
    # Recompute the entire frequency search by direct sine/cosine projections.
    angles = 2*np.pi*np.outer(np.arange(n), np.arange(lo,hi+1))/n
    direct = (samples@np.cos(angles))**2 + (samples@np.sin(angles))**2
    if not np.allclose(power,direct[0]) or not np.allclose(maxima,direct.max(axis=1)):
        raise ValueError("Independent spectral check failed.")
    hits = int(np.count_nonzero(maxima[1:] >= maxima[0]*(1-1e-12)))
    return dict(period=n/(lo+int(power.argmax())), adjusted_p=(hits+1)/len(samples), permutations=1999,
                cycles=[lo,hi], limitations=["The permutation null assumes exchangeable noise."])


def spatial(spec, points, program):
    queries = [(p.x,p.y,None) for p in spec.predict]+[(x,y,i) for i,(x,y,_) in enumerate(points)]
    groups = []
    for x,y,index in queries:
        group = [((a-x)**2+(b-y)**2,z) for j,(a,b,z) in enumerate(points) if j!=index]
        if min(d for d,_ in group) == 0:
            raise ValueError("Prediction coincides with a sample.")
        groups.append(group)
    weights = iter(fs.evaluate(program, [[d] for g in groups for d,_ in g]))
    results = []
    for group in groups:
        w = [next(weights)[0] for _ in group]
        results.append(float(np.average([v for _,v in group],weights=w)))
        reference = math.fsum(v/d for d,v in group)/math.fsum(1/d for d,_ in group)
        fs.compare([[results[-1]]],[[reference]])
    predictions = {p.label:v for p,v in zip(spec.predict,results)}
    errors = [abs(v-row[2]) for v,row in zip(results[len(predictions):],points)]
    return dict(predictions=predictions, hotspots=[k for k,v in predictions.items() if v>spec.threshold],
                mae=math.fsum(errors)/len(errors), limitations=["Validation holds out one location at a time."])


def execute(root, project, step):
    spec = project.analysis
    data = adapt(root, project, step["stage"])
    if spec.kind == "sources":
        return data
    program = step["program"]
    if spec.kind == "formula":
        trees = fs.parse(*fs.contract(spec))
        result = fs.evaluate(program,[data])
        fs.compare(result, [[fs.reference(t,data) for t in trees]])
        answer = dict(values={e.label:v for e,v in zip(spec.equations,result[0])},
                      limitations=["Arithmetic verified conditional on the reviewed model and variable mapping."])
    elif spec.kind == "allocation":
        answer = allocation(spec,data,program)
    elif spec.kind == "spatial":
        answer = spatial(spec,data,program)
    else:
        answer = spectrum(data,program)
    return dict(status="computed", independent_check="passed", skill=step["program_digest"], **answer)

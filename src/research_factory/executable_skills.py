"""Develop, test, pin and share data-free numerical programs."""
from fractions import Fraction
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from . import capability_verifier as verifier
from .approval import sha256_file
from .capability_contracts import Program, Survey, Estimate
from .research_project import digest, encode, inside, write_new
from .workflow_tools import require

WORKER = Path(__file__).with_name("skill_worker.py")


def name(scale):
    if scale not in {"total", "share"}:
        raise ValueError("Unsupported estimand.")
    return f"stratified_{scale}@1"


def run_program(program, cases):
    """Only the bundled interpreter runs. The skill is JSON and has no I/O instructions."""
    with tempfile.TemporaryDirectory(prefix="arf-check-") as folder:
        try:
            process = subprocess.run([sys.executable, "-I", "-S", "-B", str(WORKER.resolve())],
                                     input=encode({"program": program.model_dump(), "cases": cases}),
                                     stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                     cwd=folder, timeout=15, check=False)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Skill execution exceeded its time limit.") from exc
    if process.returncode:
        raise ValueError("Invalid or undefined numerical program.")
    output = json.loads(process.stdout)
    if len(output) != len(cases):
        raise ValueError("Missing skill result.")
    return [[Estimate.model_validate({k: float(Fraction(v)) for k, v in row.items()}).model_dump()
             for row in group] for group in output]


def check(program, tests):
    try:
        outputs = run_program(program, [t["groups"] for t in tests])
    except ValueError:
        return ["invalid_program"]
    return [f"{test['id']}.{field}" for test, output in zip(tests, outputs, strict=True)
            for field in verifier.failures(output, test["expected"])]


def synthesize(scale, previous, failures):
    """Compose a per-row expansion, reduction and optional population normalization."""
    denominator = ["population", "sum", "div"] if scale == "share" else []
    formulas = {"point": ["positive", "sample", "div", "population", "mul", "sum"],
                "low": ["lower", "sum"], "high": ["upper", "sum"]}
    # Preserve working components when repairing an existing candidate.
    result = previous.model_dump() if previous else {}
    failed = {f.split(".")[-1] for f in failures}
    for key, code in formulas.items():
        if not previous or key in failed or "invalid_program" in failed:
            result[key] = code + denominator
    return Program(**result)


def model_developer(scale, previous, failures):
    from .model_roles import invoke_role
    packet = dict(estimand=scale, previous=previous.model_dump() if previous else None, failures=failures)
    return Program.model_validate(invoke_role("capability_developer", packet, {}))


def bundle(scale, program, tests, attempts):
    return {"schema_version": 1, "id": name(scale), "level": 2, "operation": "statistics",
            "applicability": "Two disjoint groups with exhaustive strata and uniform sampling without replacement.",
            "assumptions": ["Correct labels", "Known stratum sizes", "Comparable outcome definitions"],
            "limitation": "No inference about unobserved strata or coverage outside the sampling frame.",
            "method": "Expand binary stratum rates. Invert hypergeometric tails with simultaneous Bonferroni coverage.",
            "references": ["Exact finite-population inversion", "Bonferroni inequality", "scipy.stats.hypergeom"],
            "input_schema": Survey.model_json_schema(), "output_schema": Estimate.model_json_schema(),
            "program": program.model_dump(), "interpreter_sha256": sha256_file(WORKER),
            "verifier_sha256": sha256_file(Path(verifier.__file__)),
            "tests": tests, "attempts": attempts}


def folder(root, scale):
    return inside(root, "plans/_skills/executable/" + name(scale))


def validate(package, scale):
    program = Program.model_validate(package["program"])
    tests = verifier.suite(scale)
    attempts = package["attempts"]
    if not isinstance(attempts, list) or not 1 <= len(attempts) <= 4:
        raise ValueError("Invalid development history.")
    verified = []
    for trial in attempts:
        candidate = Program.model_validate(trial["program"])
        if trial["developer"] not in ("model", "local"):
            raise ValueError("Unknown developer.")
        failed = check(candidate, tests)
        verified.append(dict(program=candidate.model_dump(), failures=failed, level=1,
                             developer=trial["developer"], suite=digest(tests)))
    if digest(package) != digest(bundle(scale, program, tests, verified)):
        raise ValueError("Skill contract or verifier changed. Reverify before use.")
    if failed or candidate != program:
        raise ValueError("Skill failed independent verification.")
    return program


def candidate(root, scale):
    package = registered(root, scale)
    if package:
        return package
    path = inside(root, f"plans/_skills/executable/{name(scale)}/candidate.json")
    if path.exists():
        proposal = json.loads(path.read_bytes())
        validate(proposal, scale)
        return proposal


def registered(root, scale):
    base = folder(root, scale)
    if not base.exists():
        return None
    path = inside(base, "skill.json")
    if not path.exists():
        return None
    package = json.loads(path.read_bytes())
    if digest(package) != json.loads(inside(base, "registration.json").read_bytes())["digest"]:
        raise ValueError("Modified skill.")
    return package


def install(root, scale, package, origin):
    base = folder(root, scale)
    base.mkdir(parents=True, exist_ok=True)
    write_new(inside(base, "registration.json"), {"digest": digest(package), "origin": origin})
    write_new(inside(base, "skill.json"), package)


def develop(root, project, scale, *, model=False, developer=None):
    require(project, ["statistics"])
    existing = candidate(root, scale)
    if existing:
        validate(existing, scale)
        return {"status": "reused", "id": name(scale), "digest": digest(existing)}
    if model:
        require(project, ["network", "model"])
    # Freeze the independent oracle before the developer sees a task. No data rows or answers sent.
    tests = verifier.suite(scale)
    base = folder(root, scale)
    base.mkdir(parents=True, exist_ok=True)
    spec = inside(base, "verification-suite.json")
    if not spec.exists():
        write_new(spec, tests)
    if digest(json.loads(spec.read_bytes())) != digest(tests):
        raise ValueError("Changed verification suite.")
    propose = developer or (model_developer if model else synthesize)
    history = []
    previous = None
    failed = []
    for _ in range(project.skill_rounds):
        program = Program.model_validate(propose(scale, previous, failed))
        failed = check(program, tests)
        trial = {"program": program.model_dump(), "failures": failed, "level": 1,
                 "developer": "model" if model else "local", "suite": digest(tests)}
        history.append(trial)
        record = inside(base, "attempt-" + digest(trial) + ".json")
        if not record.exists():
            write_new(record, trial)
        if not failed:
            package = bundle(scale, program, tests, history)
            write_new(inside(base, "candidate.json"), package)
            return dict(status="verified", id=name(scale), digest=digest(package), attempts=history)
        if program == previous:
            break
        previous = program
    return dict(status="blocked", level=1 if history else 0, attempts=history,
                next_action="Review the failed metrics or enable bounded skill rounds.")


def apply_verified(root, survey, pin):
    package = registered(root, survey.estimand)
    if not package or digest(package) != pin:
        raise ValueError("The approved procedure is missing or changed.")
    groups = survey.groups()
    reference = verifier.reference(groups, survey.estimand)
    result, = run_program(Program.model_validate(package["program"]), [groups])
    if verifier.failures(result, reference):
        raise ValueError("Independent recalculation disagrees with the generated method.")
    a, b = result
    contrast = Estimate(point=b["point"]-a["point"], low=b["low"]-a["high"], high=b["high"]-a["low"])
    direction = "increase" if contrast.low > 0 else "decrease" if contrast.high < 0 else "inconclusive"
    verifier.check_contrast(contrast.model_dump(), direction, reference)
    sample = digest(sorted(sorted(map(digest, group)) for group in groups))
    return dict(status=direction, estimand=survey.estimand, first=a, second=b,
                sample_digest=sample,
                groups=[survey.first, survey.second], difference=contrast.model_dump(),
                simultaneous_confidence=.95, independent_check="passed", skill=pin,
                limitations=package["assumptions"]+[package["limitation"]])

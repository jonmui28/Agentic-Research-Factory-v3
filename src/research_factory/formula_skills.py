"""Develop reusable arithmetic programs under a closed, versioned contract."""
import ast
from fractions import Fraction
import json
import math
import operator
from pathlib import Path
import random
import re
import subprocess
import sys
import tempfile

from . import model_roles
from .approval import sha256_file
from .capability_contracts import FormulaProgram
from .research_project import digest, encode, inside, write_new
from .workflow_tools import require

WORKER = Path(__file__).with_name("formula_worker.py")
OPS = {ast.Add: ("+", operator.add), ast.Sub: ("-", operator.sub),
       ast.Mult: ("*", operator.mul), ast.Div: ("/", operator.truediv)}


def contract(spec):
    if spec.kind == "formula":
        if len({e.label for e in spec.equations}) != len(spec.equations):
            raise ValueError("Output names must be distinct.")
        return len(spec.paths), [e.expression for e in spec.equations]
    if spec.kind == "allocation":
        return 2, [spec.term]
    if spec.kind == "spatial":
        return 1, ["1 / x0"]
    if spec.kind == "spectrum":
        return 2, ["x0*x0 + x1*x1"]
    raise ValueError("Unknown calculation.")


def parse(width, expressions):
    trees = []
    used = set()
    for expr in expressions:
        if not re.fullmatch(r"[0-9x. +*/()-]{1,240}", expr):
            raise ValueError("Only arithmetic expressions are supported.")
        try:
            tree = ast.parse(expr.strip(), mode="eval").body
        except (SyntaxError, RecursionError, ValueError) as exc:
            raise ValueError("Invalid expression.") from exc
        nodes = list(ast.walk(tree))
        if len(nodes) > 96:
            raise ValueError("Too many arithmetic operations.")
        names = {n.id for n in nodes if isinstance(n, ast.Name)}
        if not names or not names <= {f"x{i}" for i in range(width)}:
            raise ValueError("Check variable bindings.")
        used.update(names)
        for node in nodes:
            if isinstance(node, ast.Constant):
                if not re.fullmatch(r"[0-9]{1,12}(?:[.][0-9]{1,12})?", str(node.value)):
                    raise ValueError("Invalid literal.")
            elif type(node) not in (ast.Name, ast.Load, ast.BinOp, ast.UnaryOp, ast.USub, *OPS):
                raise ValueError("Unsupported arithmetic operator.")
        trees.append(tree)
    if len(used) != width:
        raise ValueError("Unused inputs.")
    return trees


def reference(node, row):
    if isinstance(node, ast.Name):
        return Fraction(str(row[int(node.id[1:])]))
    if isinstance(node, ast.Constant):
        return Fraction(str(node.value))
    if isinstance(node, ast.UnaryOp):
        return -reference(node.operand, row)
    return OPS[type(node.op)][1](reference(node.left, row), reference(node.right, row))


def compile_local(node):
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Constant):
        return str(node.value)
    if isinstance(node, ast.UnaryOp):
        return "0 " + compile_local(node.operand) + " -"
    return " ".join([compile_local(node.left), compile_local(node.right), OPS[type(node.op)][0]])


def evaluate(program, rows):
    with tempfile.TemporaryDirectory(prefix="arf-arithmetic-") as tmp:
        try:
            p = subprocess.run([sys.executable, "-I", "-S", "-B", str(WORKER.resolve())],
                               input=encode([program, rows]), cwd=tmp, timeout=15,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        except subprocess.TimeoutExpired as exc:
            raise ValueError("Arithmetic worker timed out.") from exc
    if p.returncode:
        raise ValueError("Undefined or malformed calculation.")
    return json.loads(p.stdout)


def compare(actual, expected):
    if len(actual) != len(expected) or any(
            len(a) != len(b) or any(not math.isclose(x, float(y), rel_tol=1e-10, abs_tol=1e-11)
                                   for x,y in zip(a,b)) for a,b in zip(actual,expected)):
        raise ValueError("Independent calculation disagrees.")


def challenges(width, trees):
    rng = random.Random(7305)
    rows = [[0]*width, [1]*width, list(range(1,width+1))]
    rows.extend([[rng.randrange(1, 500)/7 for _ in range(width)] for _ in range(14)])
    cases = []
    for row in rows:
        try:
            expected = [float(reference(t,row)) for t in trees]
        except ZeroDivisionError:
            continue
        cases.append(dict(inputs=row, expected=expected))
    if len(cases) < 10:
        raise ValueError("Insufficient defined test cases.")
    return cases


def check(code, tests):
    compare(evaluate(code, [t["inputs"] for t in tests]), [t["expected"] for t in tests])


def develop(root, project, *, model, pinned):
    require(project, ["statistics"])
    width, expressions = contract(project.analysis)
    trees = parse(width, expressions)
    tests = challenges(width, trees)
    spec = dict(version=1, variables=width, expressions=expressions, tests=tests,
                operation="statistics", worker=sha256_file(WORKER), verifier=sha256_file(Path(__file__)))
    key = digest(spec)
    base = inside(root, "plans/_skills/executable/formula-" + key)
    path = inside(root, f"plans/_skills/executable/formula-{key}/skill.json")
    if not path.exists():
        path = inside(root, f"plans/_skills/executable/formula-{key}/candidate.json")
    if not path.exists():
        if pinned:
            raise ValueError("Missing pinned arithmetic skill.")
        if not project.skill_rounds:
            return None
        if model:
            require(project, ["model", "network"])
        base.mkdir(parents=True, exist_ok=True)
        suite = inside(base, "suite.json")
        if not suite.exists():
            write_new(suite, spec)
        if digest(json.loads(suite.read_bytes())) != key:
            raise ValueError("Changed arithmetic verification suite.")
        previous, failures = [], []
        for i in range(project.skill_rounds):
            packet = dict(variables=width, expressions=expressions, previous=previous, failures=failures)
            if model:
                candidate = model_roles.invoke_role("formula_developer", packet, {})
            else:
                candidate = {"postfix": [compile_local(tree) for tree in trees]}
            code = FormulaProgram.model_validate(candidate).postfix
            failures = []
            try:
                check(code, tests)
            except ValueError as exc:
                failures = [str(exc)]
            trial = dict(program=code, developer="model" if model else "local", round=i+1,
                         failures=failures, suite=key)
            receipt = inside(base, "attempt-" + digest(trial) + ".json")
            if not receipt.exists():
                write_new(receipt, trial)
            if not failures:
                write_new(path, dict(contract=spec, program=code, receipt=digest(trial)))
                break
            if previous == code:
                break
            previous = code
        else:
            return None
        if not path.exists():
            return None
    package = json.loads(path.read_bytes())
    code = FormulaProgram(postfix=package["program"]).postfix
    if digest(package["contract"]) != key or not re.fullmatch("[0-9a-f]{64}",package["receipt"]):
        raise ValueError("Changed arithmetic skill.")
    trial = json.loads(inside(base, "attempt-" + package["receipt"] + ".json").read_bytes())
    if digest(trial) != package["receipt"] or trial["program"] != code or trial["failures"] or trial["suite"] != key:
        raise ValueError("Invalid arithmetic verification history.")
    if not pinned:
        check(code, tests)
    return dict(procedure="formula@1", program_digest=digest(package), program=code,
                verification_cases=len(tests), contract=key)

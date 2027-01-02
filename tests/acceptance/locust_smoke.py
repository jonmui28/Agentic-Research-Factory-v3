"""Explicit live check of Slurm, the formula worker and a public reference dataset."""
import argparse
import json
from pathlib import Path
import shlex

from research_factory.ssh_campaign import _ssh, read_target


def check():
    import contextlib
    import io
    import math
    import os
    import statistics
    import sys
    from types import ModuleType

    if not os.environ.get("SLURM_JOB_ID"):
        raise RuntimeError("Expected a Slurm allocation")
    module = ModuleType("formula_worker")
    exec(worker, module.__dict__)
    for expression, row, expected in [
        ("x0 x1 /", [245, 70], 3.5),
        ("x0 x1 + x2 /", [1, 2, 6], 0.5),
        ("x0 x1 -", [1, 3], -2),
    ]:
        output = io.StringIO()
        sys.stdin = io.StringIO(json.dumps([[expression], [row]]))
        with contextlib.redirect_stdout(output):
            exec(worker, {"__name__": "__main__"})
        if json.loads(output.getvalue()) != [[expected]]:
            raise ValueError("Incorrect worker output")
    for expression in ["x0 0 /", "x0 arbitrary", "x0 x0", "x0 " * 81]:
        try:
            module.execute(expression, [123])
        except (ValueError, IndexError, ZeroDivisionError):
            continue
        raise ValueError("Invalid expression accepted")

    values = packet["observations"]
    for delta in (0, 1):
        data = [values[0] + delta * len(values), *values[1:]]
        result = statistics.mean(data)
        if not math.isclose(result, packet["mean"] + delta, rel_tol=0, abs_tol=1e-9):
            raise ValueError("Reference mismatch")
    print("Slurm job", os.environ["SLURM_JOB_ID"], "passed 3 calculations, 4 rejections and 2 mean checks")


def run(profile):
    import inspect

    target = read_target(profile)
    here = Path(__file__).resolve().parent
    source = (here.parents[1] / "src/research_factory/formula_worker.py").read_text(encoding="utf8")
    fixture = json.loads((here / "nist.json").read_bytes())
    program = "\n".join([
        "import json", "worker = " + ascii(source), "packet = " + ascii(fixture),
        inspect.getsource(check), "check()",
    ])
    command = shlex.join([
        "srun", "--immediate=30", "--nodes=1", "--ntasks=1", "--cpus-per-task=1",
        "--mem=512M", "--time=00:01:00", "--account=" + target["account"],
        "--partition=" + target["partition"], "--qos=" + target["qos"],
        target["python"], "-B", "-I", "-S", "-",
    ])
    print(_ssh(target, command, program.encode("ascii")).decode().strip())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ssh-profile", type=Path, required=True)
    run(parser.parse_args().ssh_profile)

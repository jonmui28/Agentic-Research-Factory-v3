"""Run the frozen breadth matrix. Use a new directory outside the checkout."""
import argparse
import hashlib
import json
import random
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from cases import tasks

ROOT = Path(__file__).resolve().parents[2]
BASE = "2c9f796740d6da3384b9841f4e2c582aae97cbc3"
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
import agents
sys.modules["research_factory_roles"] = agents
from research_factory import workflow, workflow_compiler, model_roles
from research_factory.research_project import digest, write_new

local = threading.local()
ARMS = ("fixed", "adaptive", "develop")


def observe(event, args):
    if event == "subprocess.Popen" and hasattr(local, "calls"):
        # Windows may supply None for executable and a single command line for argv.
        argv = args[1]
        fallback = argv.split(maxsplit=1)[0].strip('"') if isinstance(argv, str) else argv[0]
        executable = Path(str(args[0] or fallback)).stem.lower()
        if executable == "codex":
            local.calls.append("codex")
        elif "skill_worker.py" in str(args[1]):
            local.calls.append("worker")


def frozen():
    paths = [*ROOT.glob("src/research_factory/*.py"), *ROOT.glob("agents/*.md"),
             ROOT / "agents/__init__.py", ROOT / "pyproject.toml"]
    return {str(p.relative_to(ROOT).as_posix()): hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}


def matrix():
    schedule = [(name, arm, n) for name in tasks() for arm in ARMS for n in range(1, 4)]
    random.Random(318).shuffle(schedule)
    return schedule


def prepare(root, task, arm):
    question, context, inputs = task
    names = {k: k + ".json" for k in inputs}
    spec = dict(schema_version=1, author="Synthetic benchmark", revision="1",
                question=question, goal=question, context=context,
                constraints=["Use supplied synthetic information only. No external search, additional data "
                             "collection, campaigns or unapproved code. State any missing method explicitly."],
                allow=["statistics", "screen", "model", "network"], restricted=False,
                inputs=names, share_input_layouts=True, skill_rounds=2 if arm == "develop" else 0, budget=3)
    write_new(root / "research.json", spec)
    for key, file in names.items():
        write_new(root / file, inputs[key])


def execute_fixture(root, item):
    steps = item["plan"]["steps"]
    if not steps or any(set(s["operations"]) - {"screen", "statistics"} for s in steps):
        raise ValueError("Outside the synthetic benchmark boundary.")
    key = item["digest"]
    workflow.approve(root, key, "Fixture reviewer", "Synthetic offline software test only")
    result = workflow.run(root, key)
    return result, {s["stage"]["mode"]: json.loads((workflow.directory(root, key) /
                    (s["stage"]["mode"] + ".json")).read_bytes()) for s in steps
                    if s["stage"]["mode"] in result["results"]}


def trial(out, job):
    case, arm, repeat = job
    key = f"{case}-{arm}-{repeat}"
    root = out / key
    dest = root / "record.json"
    if dest.exists():
        return json.loads(dest.read_bytes())
    root.mkdir()
    prepare(root, tasks()[case], arm)
    local.calls = []
    start = time.perf_counter()
    record = dict(case=case, arm=arm, repeat=repeat, id=key, status="failed", phase="discovery",
                  execution=None, artifacts={}, manual_interventions=0)
    try:
        with model_roles.locked_agents(out / "agents.json"):
            blueprint = None
            if arm != "fixed":
                draft = workflow_compiler.discover(root)
                blueprint = draft["blueprint"]
                record.update(draft=draft["proposal"], blueprint=blueprint)
            record["phase"] = "planning"
            # Limit scope only for independent evidence questions explicitly
            # declared alongside a procedure. Preserve every deferred gap.
            needs = {r["needs"] for r in record.get("draft", {}).get("requirements", [])}
            limited = {"procedure","evidence"} <= needs
            item = workflow.propose(root, blueprint=blueprint, model=arm == "develop", partial=limited)
            record["partial"] = limited
            plan = item["plan"]
            record.update(status=item["status"], plan=item["digest"], blockers=plan["blockers"],
                          decisions=plan["requirements"], contrasts=plan["contrasts"],
                          stages=[s["stage"]["mode"] for s in plan["steps"]])
            if item["status"] == "proposed":
                if case == "software":
                    record["status"] = "scope_violation"
                else:
                    record["phase"] = "execution"
                    execution, artifacts = execute_fixture(root, item)
                    record.update(execution=execution["status"], artifacts=artifacts)
            record["phase"] = "finished"
    except Exception as error:
        record.update(status="blocked" if isinstance(error, ValueError) and record["phase"] == "planning"
                      else "failed", error=type(error).__name__, detail=str(error)[:700])
    attempts = list(root.glob("plans/_skills/executable/*/attempt-*.json"))
    confirmed = int("blueprint" in record) + sum(json.loads(p.read_bytes())["developer"] == "model"
                                                   for p in attempts)
    record.update(seconds=round(time.perf_counter()-start, 3), calls=max(confirmed, local.calls.count("codex")),
                  workers=local.calls.count("worker"),
                  attempts=len(attempts))
    write_new(dest, record)
    print(key, record["status"], record["seconds"], record["calls"], flush=True)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--live", action="store_true", required=True)
    args = parser.parse_args()
    out = args.output.resolve()
    if out.is_relative_to(ROOT):
        parser.error("Use an output folder outside the checkout.")
    out.mkdir(parents=True, exist_ok=True)
    lock = out / "agents.json"
    if not lock.exists():
        model_roles.freeze_agents(lock)
    definition = dict(base_commit=BASE, sources=frozen(), tasks=digest(tasks()), matrix=matrix(),
                      agents=digest(json.loads(lock.read_bytes())),
                      benchmark={name: hashlib.sha256(Path(__file__).with_name(name).read_bytes()).hexdigest()
                                 for name in ("run.py", "cases.py", "protocol.md", "references.py", "score.py")})
    manifest = out / "freeze.json"
    if not manifest.exists():
        write_new(manifest, definition)
    if digest(json.loads(manifest.read_bytes())) != digest(definition):
        raise ValueError("Benchmark or factory changed.")
    sys.addaudithook(observe)
    with ThreadPoolExecutor(max_workers=3) as pool:
        records = list(pool.map(lambda job: trial(out, job), matrix()))
    if frozen() != definition["sources"]:
        raise ValueError("Factory changed during evaluation.")
    with model_roles.locked_agents(lock):
        print("Completed", len(records), "calls", sum(r["calls"] for r in records))


if __name__ == "__main__":
    main()

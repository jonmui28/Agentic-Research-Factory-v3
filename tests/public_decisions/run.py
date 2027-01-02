"""Execute local decisions in fresh, separately approved projects. No answer key imports."""
import argparse
import hashlib
import json
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

HOME = Path(__file__).resolve().parent
ROOT = HOME.parents[1]
sys.path[:0] = [str(ROOT / "src"), str(ROOT)]
import agents
sys.modules["research_factory_roles"]=agents
from research_factory import workflow as wf, workflow_tools, model_roles


def read(path):
    return json.loads(path.read_bytes())


def hashed(path):
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def freeze():
    files = [HOME / n for n in ("run.py", "questions.json", "records.json", "score.py", "protocol.md")]
    for subdir in ("src", "agents"):
        files.extend(p for p in (ROOT / subdir).rglob("*") if p.suffix in (".py", ".md"))
    return dict(revision=subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                files={p.relative_to(ROOT).as_posix(): hashed(p) for p in sorted(files)})


def packet(name, rows):
    """Local schema translation only. All claims below are editorial prompts."""
    if name == "applications":
        values = {(department, group, outcome): count for department, group, outcome, count in rows}
        strata = []
        for group in ("Male", "Female"):
            for dep in "ABCDEF":
                n = values[dep, group, "Admitted"]
                total = n + values[dep, group, "Rejected"]
                # A census in both groups. Preserve every count under the 500-row contract limit.
                parts = (total+499)//500
                for j in range(parts):
                    size = total//parts + int(j < total%parts)
                    count = n//parts + int(j < n%parts)
                    strata.append(dict(group=group, stratum=f"{dep}{j+1}", population=size,
                                       sample=size, positive=count))
        return [dict(first="Male", second="Female", estimand="share",
                     sampling="uniform_without_replacement", rows=strata)]
    if name == "transport":
        records = [dict(unit=str(month), comparison="road", period="before" if year == 1981 else "after",
                        events=fatalities, exposure=distance) for year, month, fatalities, distance in rows]
        return [dict(comparisons=["road"], before="1981", after="1984", exposure_unit="distance unit",
                     confounders=["travel patterns", "seat belt legislation", "calendar trends"], rows=records)]
    if name == "light":
        return [dict(observations=rows, target=299.8500, tolerance=.0001, source_version="1879 reading ledger")]
    if name == "air":
        return [dict(observations=[value for month, value in rows if start <= month <= end],
                     target=500, tolerance=30, source_version=label)
                for start, end, label in [(1, 12, "1960 full year"), (6, 8, "1960 June through August")]]
    raise ValueError("Unknown packet")


def attempt(root, question, files, rounds, reverse, route=None):
    inputs = {}
    for i, table in enumerate(reversed(files) if reverse else files):
        inputs[f"item{i}"] = f"records{i}.json"
        (root / inputs[f"item{i}"]).write_text(json.dumps(table), encoding="utf8")
    spec = dict(schema_version=1, revision="1",question=question, goal="Decide whether to release the result",
              author="Synthetic author",allow=["statistics"],budget=1,inputs=inputs,skill_rounds=rounds)
    if route:
        spec["stages"] = [dict(mode=route, source=inputs["item0"])]
    (root / "research.json").write_text(json.dumps(spec), encoding="utf8")
    log = dict(question=question, rounds=rounds, reversed_inputs=reverse,
               packet=wf.digest([question, files]), routes=[], tools=[], external=[])
    dispatch = workflow_tools.dispatch

    def observe(path, project, step, data, checkpoint):
        log["tools"].append(step["stage"].mode)
        if log["tools"] != log["routes"] or set(step["operations"]) != {"statistics"}:
            log["external"].append("unapproved dispatch")
            raise RuntimeError("Tool request outside the approved plan")
        return dispatch(path, project, step, data, checkpoint)

    def deny(*args, **kwargs):
        log["external"].append("forbidden")
        raise RuntimeError("External operation refused")

    start = time.perf_counter()
    with patch.object(workflow_tools, "dispatch", observe), patch.object(socket.socket, "connect", deny), \
            patch.object(model_roles, "invoke_role", deny):
        try:
            try:
                draft = wf.propose(root)
            except ValueError as error:
                if not str(error).startswith("Clarify"):
                    raise
                log.update(status="clarify", request=str(error))
                return log
            plan = draft["plan"]
            log.update(status=draft["status"], key=draft["digest"], cost=plan["cost"], blockers=plan["blockers"])
            if plan["execution_authorized"] or log["tools"]:
                raise RuntimeError("Planning authorized work")
            for step in plan["steps"]:
                route = step["stage"].mode if hasattr(step["stage"],"mode") else step["stage"]["mode"]
                log["routes"].append(route)
                if not all(step[k] for k in ("owner","skills","check")):
                    raise RuntimeError("Missing owner, skill or check")
                if step.get("development"):
                    log["development"] = step["development"]["status"]
            if draft["status"] != "proposed":
                return log
            if plan["cost"] > 1 or len(plan["steps"]) != 1:
                log.update(status="budget_stop")
                return log
            key = draft["digest"]
            wf.approve(root, key, "Benchmark operator", "Synthetic approval for local numerical comparison only.")
            state = wf.run(root, key)
            log.update(status=state["status"], evidence=state["evidence_digest"], findings=state["findings"])
            log["artifacts"] = {m:read(wf.directory(root,key)/(m+".json")) for m in state["results"]}
            log["receipts"] = all(
                read(wf.directory(root,key)/(mode+".receipt.json"))["digest"] == wf.digest(artifact)
                for mode,artifact in log["artifacts"].items())
            log["receipt_digests"] = {m:wf.digest(v) for m,v in log["artifacts"].items()}
        except Exception as exc:
            detail = str(exc).replace(str(root), "<project>")
            log.update(status="error", error=type(exc).__name__, detail=detail[:320])
        finally:
            log["seconds"] = round(time.perf_counter() - start, 4)
    return log


def run(output):
    locked = read(HOME/"freeze.json")
    if freeze() != locked:
        raise ValueError("Changed registration or candidate")
    output.mkdir(exist_ok=False, parents=True)
    data = read(HOME/"records.json")
    briefs = read(HOME/"questions.json")
    with (output/"trials.jsonl").open("x", encoding="utf8") as stream:
        for name, versions in briefs.items():
            files = packet(name, data[name]["rows"])
            for i, question in enumerate(versions):
                for repeat in (1, 2):
                    for rounds in ((0,2) if repeat == 1 else (2,0)):
                        with tempfile.TemporaryDirectory() as folder:
                            outcome = attempt(Path(folder), question, files, rounds, repeat == 2)
                        print(json.dumps(dict(case=name, wording=i, repeat=repeat, **outcome),
                                         ensure_ascii=True, allow_nan=False), file=stream, flush=True)
    if freeze() != locked:
        raise ValueError("Trial inputs changed")
    # Positive controls are isolated and run only after every scored output is closed.
    with (output/"controls.jsonl").open("x", encoding="utf8") as stream:
        for name, route in [("applications", "estimation"), ("transport", "observational"), ("light", "replication")]:
            for rounds in (0,2):
                with tempfile.TemporaryDirectory() as folder:
                    outcome = attempt(Path(folder), briefs[name][0], packet(name,data[name]["rows"]),
                                      rounds, False, route)
                print(json.dumps(dict(case=name, **outcome), allow_nan=False), file=stream, flush=True)
    if freeze() != locked:
        raise ValueError("Setup changed during control runs")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    run(parser.parse_args().output.resolve())

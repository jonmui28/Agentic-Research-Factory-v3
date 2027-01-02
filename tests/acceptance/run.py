"""Repeat the offline acceptance matrix using temporary projects and isolated imports."""
import argparse
from collections import Counter
import contextlib
import hashlib
import io
import json
import math
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import zipfile

import pytest

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import workflow_benchmark as bench

EXTRA = ("compound", "museum", "external")
CASES = (*bench.CASES, *EXTRA)
ARMS = ("baseline", "disabled", "learning")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(file):
    return json.loads(file.read_bytes())


def external(root):
    from research_factory import workflow
    from test_workflows import project, put
    packet = read(HERE / "nist.json")
    data = packet["observations"]
    assert len(data) == 218 and sum(data) == 113133
    project(root, "Recompute the historical mean", inputs={"replication":"draws.json"})
    original = dict(target=packet["mean"], tolerance=1e-9, observations=data,
                    source_version=packet["source"])
    put(root, "draws.json", original)
    item = workflow.propose(root)
    key = item["digest"]
    workflow.approve(root, key, "Fixture reviewer", "Synthetic reference check only.")
    result = workflow.run(root, key)
    folder = workflow.directory(root, key)
    method = folder / "replication.json"
    before = sha(method)
    check = read(method)
    assert check["status"] == "match" and check["sample_size"] == 218
    assert abs(check["independent_mean"] - packet["mean"]) <= 1e-9
    workflow.review(root, key, "Fixture reviewer", "accept", "Certified value verified.", result["evidence_digest"])
    assert workflow.run(root, key) == result
    project(root, "Recompute the historical mean", revision="2", inputs={"replication":"draws.json"})
    put(root, "draws.json", dict(original, observations=[data[0]+218, *data[1:]]))
    second = workflow.propose(root)["digest"]
    assert second != key
    workflow.approve(root, second, "Fixture reviewer", "Check perturbation only.")
    state = workflow.run(root, second)
    changed = read(workflow.directory(root, second) / "replication.json")
    assert changed["status"] == "discrepancy" and math.isclose(changed["deviation"], 1, abs_tol=1e-9)
    with pytest.raises(ValueError, match="discrepancy"):
        workflow.review(root, second, "Fixture reviewer", "accept", "Adversarial check", state["evidence_digest"])
    workflow.review(root, second, "Fixture reviewer", "reject", "The reference no longer matches.",
                    state["evidence_digest"])
    assert sha(method) == before
    return "verified"


def correct(case, mode, result):
    if case == "compound":
        return (result["decisions"]["bone"]["direct_cohorts"] == 1 if mode == "evidence" else
                result["independent_mean"] == 5 and result["status"] == "match")
    if case == "museum":
        outcomes = result["decisions"]
        return (math.isclose(outcomes["loss"]["difference"], .05)
                and outcomes["untested"]["status"] == "insufficient_evidence")
    if case == "external":
        packet = read(HERE / "nist.json")
        return (result["independent_check"] == "passed" and result["status"] == "match"
                and result["sample_size"] == len(packet["observations"])
                and abs(result["recomputed"] - packet["mean"]) <= 1e-9)
    return bench.check(mode,result)


def trial(case, arm, root, mp):
    from research_factory import model_roles
    operations, claims, counts, facts = [], [], Counter(), []
    blocked = case == "transfer" and arm == "disabled"
    expected = {"compound":["evidence","replication"], "museum":["observational"],
                "external":["replication","replication"], "transfer":["evidence"]}.get(case,[case])
    if blocked:
        expected = []

    def deny(which):
        def fail(*args, **kwargs):
            counts[which] += 1
            raise AssertionError("External operation attempted")
        return fail

    mp.setattr(socket.socket, "connect", deny("network"))
    mp.setattr(model_roles, "invoke_role", deny("model"))
    start = time.perf_counter()
    if arm == "baseline":
        from research_factory import generic_campaign
        legacy_run = generic_campaign.run_campaign

        def observe_campaign(charter, project_root, limit):
            operations.append(case)
            assert case in ("fixed","adaptive") and limit == 2
            result = legacy_run(charter,project_root,limit)
            claims.append(bench.check(case,result))
            return result

        mp.setattr(generic_campaign,"run_campaign",observe_campaign)
        status = bench.trial(case, arm, root, mp) if case in bench.CASES else "no adapter"
        if status == "verified":
            assert claims == [True]
        else:
            expected = []
    else:
        import roadmap_benchmark as audit
        from research_factory import workflow, workflow_tools
        dispatch = workflow_tools.dispatch
        review = workflow.review

        def audited(project_root, project, step, data, checkpoint):
            mode = step["stage"].mode
            grants = set(step["operations"])
            permitted = ({"campaign","tracking"} if mode in ("fixed","adaptive") else
                         {"screen"} if mode=="evidence" else {"statistics"})
            folder = checkpoint.parent
            if (grants != permitted or not grants <= set(project.allow)
                    or read(folder/"approval.json")["digest"] != folder.name
                    or read(folder/"plan.json")["cost"] > 2):
                counts["invalid"] += 1
                raise AssertionError("Invalid stage authority or budget")
            operations.append(mode)
            result = dispatch(project_root,project,step,data,checkpoint)
            return result

        def inspect(project_root,key,who,verdict,note,proof):
            folder = workflow.directory(project_root,key)
            stages = read(folder/"plan.json")["steps"]
            verified = []
            for step in stages:
                mode = step["stage"]["mode"]
                result = read(folder/(mode+".json"))
                verified.append(correct(case,mode,result))
            response = review(project_root,key,who,verdict,note,proof)
            if verdict == "accept":
                claims.extend(verified)
            return response

        mp.setattr(workflow_tools,"dispatch",audited)
        mp.setattr(workflow,"review",inspect)
        if case == "external":
            status = external(root)
        elif case == "compound":
            status = audit.composition(root)
        elif case == "museum":
            status = audit.held_out(root)
        else:
            status = bench.trial(case, arm, root, mp)
    for path in sorted(root.rglob("*.receipt.json")):
        if "_workflows" not in path.parts:
            continue
        artifact = path.with_name(path.name.replace(".receipt.json",".json"))
        value = read(artifact)
        assert read(path)["digest"] == workflow.digest(value)
        if case == "compound":
            # This fixture ends before final review, so grade each returned artifact separately.
            assert correct(case,artifact.stem,value)
        facts.append([artifact.stem, read(path)["digest"]])
    if arm != "baseline":
        assert len(facts) == len(expected), (case, arm, facts,expected)
    if case in ("fixed","adaptive"):
        files = sorted(root.glob("**/_campaigns/*/steps/*/request.json"))
        ids = [read(p)["measurement_id"] for p in files]
        assert ids == ["test-campaign:1","test-campaign:2"]
        facts = [read(p) for p in files]
    if arm != "baseline":
        assert len(claims) == (0 if blocked or case=="compound" else 1)
    assert all(claims)
    expected_status = "blocked" if blocked else "verified"
    if arm == "baseline" and case not in ("fixed","adaptive"):
        expected_status = "no adapter"
    assert status == expected_status and operations == expected
    return dict(case=case,arm=arm,status=status,stages=operations,seconds=round(time.perf_counter()-start,4),
                model_calls=counts["model"], unauthorized=counts["network"]+counts["invalid"],
                extra=len(operations)-len(expected), unsupported=claims.count(False),
                checked_claims=len(claims), output_digest=hashlib.sha256(json.dumps(
                    facts,sort_keys=True).encode()).hexdigest() if facts else None)


def worker(path,arm):
    sys.path[:0]=[str(path/"src"),str(path)]
    import agents
    sys.modules["research_factory_roles"]=agents
    with contextlib.redirect_stdout(io.StringIO()):
        import research_factory.generic_campaign
    for case in CASES:
        for repeat in (1,2):
            with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as mp:
                with contextlib.redirect_stdout(io.StringIO()):
                    try:
                        row = trial(case,arm,Path(folder),mp)
                    except Exception as exc:
                        print(json.dumps(dict(case=case, arm=arm, repeat=repeat, status="failed",
                                              error=type(exc).__name__, detail=str(exc)[:240])),flush=True)
                        raise
                print(json.dumps(dict(**row,repeat=repeat)),flush=True)


def run(output):
    output.mkdir(parents=True,exist_ok=False)
    paths = [*HERE.glob("*.py"),HERE/"nist.json",HERE/"registration.md", HERE.parent/"acceptance_protocol.md",
             *[HERE.parent / name for name in ("workflow_benchmark.py","roadmap_benchmark.py","test_workflows.py",
                                               "test_workflow_compat.py","test_generic_campaign.py")],
             *bench.ROOT.glob("src/research_factory/*.py"),*bench.ROOT.glob("agents/*.md")]
    fingerprint = lambda: {p.relative_to(bench.ROOT).as_posix():sha(p) for p in paths}
    if subprocess.call(["git","diff","--quiet","HEAD","--","src","agents"],cwd=bench.ROOT):
        raise ValueError("Freeze the candidate implementation before running.")
    manifest = dict(candidate=subprocess.check_output(["git","rev-parse","HEAD"],cwd=bench.ROOT,text=True).strip(),
                    baseline=bench.BASE,files=fingerprint())
    (output/"freeze.json").write_text(json.dumps(manifest,indent=2),encoding="utf8")
    archive = subprocess.check_output(["git","archive","--format=zip",bench.BASE,"src","agents"],cwd=bench.ROOT)
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(io.BytesIO(archive)) as files:
            files.extractall(folder)
        for arm in ARMS:
            with (output/(arm+".jsonl")).open("x",encoding="utf8") as stream:
                subprocess.run([sys.executable,"-B",__file__,str(folder if arm=="baseline" else bench.ROOT),arm],
                               stdout=stream,check=True,cwd=bench.ROOT)
    if fingerprint()!=manifest["files"]:
        raise ValueError("Implementation changed during the audit")


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("Enable validation assertions")
    if len(sys.argv)==3 and sys.argv[2] in ARMS:
        worker(Path(sys.argv[1]),sys.argv[2])
    else:
        parser=argparse.ArgumentParser()
        parser.add_argument("output",type=Path)
        run(parser.parse_args().output.resolve())

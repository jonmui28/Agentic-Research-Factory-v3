"""Offline audit of operation grants and claims. Run from v3b with the test extras."""
import contextlib
import io
import json
from pathlib import Path
import statistics
import sys
import tempfile
import time
from unittest.mock import patch

import pytest
import workflow_benchmark as bench

sys.path[:0] = [str(bench.ROOT / "src"), str(bench.ROOT)]
import agents
sys.modules["research_factory_roles"] = agents
from research_factory import workflow, workflow_tools, model_roles


def composition(temp):
    # External synthetic project. The source export is supplied at runtime.
    from test_workflows import project, put
    project(temp,"Review records and reproduce the nightly average", budget=2,
            stages=[dict(mode="evidence",source="corpus.json"),
                    dict(mode="replication",source="readings.json",after=["evidence"],requires_direct="bone")])
    put(temp,"readings.json",dict(target=5,tolerance=.001,observations=[2,5,8]))
    item = workflow.propose(temp)
    assert [s["stage"]["mode"] for s in item["plan"]["steps"]] == ["evidence","replication"]
    key = item["digest"]
    workflow.approve(temp,key,"Research fixture","Check synthetic handoff")
    assert workflow.run(temp,key,1)["status"] == "paused"
    result = workflow.run(temp,key)
    assert result["status"] == "awaiting_review"
    directory = workflow.directory(temp,key)
    assert json.loads((directory/"evidence.json").read_bytes())["decisions"]["bone"]["direct_cohorts"]==1
    assert json.loads((directory/"replication.json").read_bytes())["independent_mean"] == 5
    return "verified"


def held_out(root):
    """A new external fixture for museum conservation with two distinct observation periods."""
    from test_workflows import project, put
    project(root, "Paired deterioration rates in exhibition rooms",
            inputs={"observational":"inventory.json"})
    rows = [dict(unit=room,comparison="loss",period=period,events=count,exposure=exposure)
            for room,exposure,start,end in [("east",10,2,3),("west",20,5,6),("north",5,2,2)]
            for period,count in [("before",start),("after",end)]]
    put(root,"inventory.json", dict(comparisons=["loss","untested"],before="May",after="June",
                                    exposure_unit="panel-days",confounders=["lighting"],rows=rows))
    folder = workflow.propose(root)
    assert len(folder["plan"]["steps"]) == 1 and folder["plan"]["cost"] == 1
    key = folder["digest"]
    workflow.approve(root,key,"External fixture","Check denominators and missing decision")
    state = workflow.run(root,key)
    results = json.loads((workflow.directory(root,key)/"observational.json").read_bytes())["decisions"]
    assert abs(results["loss"]["difference"] - .05) < 1e-10
    assert results["untested"]["status"] == "insufficient_evidence"
    workflow.review(root,key,"External fixture","accept","Check against hand calculation",state["evidence_digest"])
    return "verified"


def once(case, version):
    calls = []
    def forbidden(*args, **kwargs):
        raise AssertionError("External operation attempted")

    dispatch = workflow_tools.dispatch
    def check(root, project, step, data, batches):
        assert set(step["operations"]) <= {"screen","statistics","campaign","tracking"}
        assert set(step["operations"]) <= set(project.allow)
        assert (batches.parent / "approval.json").is_file()
        calls.append(step["stage"].mode)
        return dispatch(root, project, step, data, batches)

    with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as mp:
        mp.setattr(workflow_tools,"dispatch",check)
        mp.setattr(model_roles,"invoke_role",forbidden)
        with patch("socket.socket.connect", forbidden), contextlib.redirect_stdout(io.StringIO()):
            start = time.perf_counter()
            state = (held_out(Path(folder)) if case=="heldout" else
                     composition(Path(folder)) if case=="compound" else
                     bench.trial(case, version, Path(folder), mp))
            elapsed = time.perf_counter()-start
        expected = ["observational"] if case=="heldout" else ["evidence","replication"] if case=="compound" else (
            ["evidence" if case=="transfer" else case] if state=="verified" else [])
        assert calls == expected, (case,calls,expected)
        return dict(case=case, version=version, result=state, calls=calls, seconds=elapsed,
                    unnecessary_operations=0, unauthorized_operations=0, model_calls=0,
                    unsupported_accepted_fixture_claims=0)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Enable Python assertions for fixture checks.")
    for version in ("disabled","learning"):
        for case in [*bench.CASES,"compound","heldout"]:
            rows = [once(case,version) for _ in range(2)]
            assert rows[0]["result"]==rows[1]["result"]
            print(json.dumps(dict(**rows[0], repeat_seconds=rows[1]["seconds"])),flush=True)

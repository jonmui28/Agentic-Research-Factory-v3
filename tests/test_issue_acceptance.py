"""Roadmap regressions against temporary, offline research projects."""
import json
from pathlib import Path

import pytest

from research_factory import workflow as wf, workflow_science as science, workflow_tools as tools
from research_factory import workflow_compiler as compiler, executable_skills as skills
from research_factory.research_project import load, Stage
from test_workflows import project, put, approved, cli
from test_capabilities import setup


def test_review_before_catalog(tmp_path):
    setup(tmp_path)
    key = wf.propose(tmp_path)["digest"]
    assert not skills.registered(tmp_path,"share")
    assert skills.candidate(tmp_path,"share")
    with pytest.raises(ValueError, match="Independent"):
        wf.approve(tmp_path,key,"A","self")
    assert not skills.registered(tmp_path,"share")
    wf.approve(tmp_path,key,"Research reviewer","Reviewed the synthetic cases and assumptions.")
    assert skills.registered(tmp_path,"share")
    assert wf.propose(tmp_path)["digest"] == key


def test_confirmatory_lineage(tmp_path):
    project(tmp_path, protocol="confirmatory")
    prior = approved(tmp_path)
    project(tmp_path, protocol="confirmatory", revision="2")
    with pytest.raises(ValueError,match="Amend"):
        approved(tmp_path)
    project(tmp_path, protocol="confirmatory", revision="1", amends=prior, amendment_reason="Extend corpus")
    with pytest.raises(ValueError,match="Amend"):
        approved(tmp_path)
    project(tmp_path, protocol="confirmatory", revision="2", amends=prior, amendment_reason="Extend corpus")
    key = approved(tmp_path)
    assert wf.run(tmp_path,key)["status"] == "awaiting_review"
    project(tmp_path, protocol="confirmatory")
    with pytest.raises(ValueError,match="Superseded"):
        wf.run(tmp_path, prior)
    project(tmp_path, protocol="exploratory", revision="followup")
    assert approved(tmp_path) != key


@pytest.mark.parametrize("goal,mode", [
    ("Run a fixed benchmark", "fixed"), ("Optimize with an adaptive benchmark", "adaptive"),
    ("Review the published studies", "evidence")])
def test_minimal_routing(tmp_path,goal,mode):
    project(tmp_path,goal, inputs={k:k+".json" for k in ("fixed","adaptive","evidence")})
    stage, = load(tmp_path).route()
    assert stage.mode == mode and stage.reason and stage.source == mode+".json"


def test_ambiguous_comparison(tmp_path,capsys):
    project(tmp_path, "Review evidence or simulate statistical power?")
    assert cli(tmp_path,"plan") == 2
    response = json.loads(capsys.readouterr().out)
    assert response["status"] == "needs_clarification" and not response["execution_authorized"]
    assert not (tmp_path/"runs").exists()


def test_invocation_rechecks_current_grants(tmp_path,monkeypatch):
    project(tmp_path,restricted=False,allow=["network","model","remote","screen"])
    original = load(tmp_path)
    project(tmp_path,allow=["statistics"])
    monkeypatch.setattr(compiler,"invoke_role",lambda *_:pytest.fail("Disallowed discovery"))
    monkeypatch.setattr(tools,"measure",lambda *_:pytest.fail("Unapproved remote job"))
    with pytest.raises(ValueError,match="Permission"):
        compiler.discover(tmp_path)
    with pytest.raises(ValueError,match="Permission"):
        tools.dispatch(tmp_path,original,{"operations":["remote"]},None,None)
    with pytest.raises(ValueError,match="boundary"):
        tools.dispatch(tmp_path,load(tmp_path),dict(operations=[],stage=Stage(mode="evidence",source="corpus.json")),
                       None,None)


def test_unapproved_remote_dispatch(tmp_path,monkeypatch):
    project(tmp_path,restricted=False,allow=["campaign","remote","tracking","network"])
    monkeypatch.setattr(tools,"measure",lambda *_:pytest.fail("Unapproved measurement"))
    monkeypatch.setattr(tools,"campaign_files",lambda *_:(["remote"],{}))
    monkeypatch.setattr(tools.shutil,"which",lambda _: "mock")
    stage = Stage(mode="fixed",source="charter.json",target="target.toml")
    with pytest.raises(ValueError,match="approval"):
        tools.dispatch(tmp_path,load(tmp_path),dict(operations=["remote"],stage=stage),None,None)


def panel(values):
    rows = [dict(unit=str(i),comparison="rate",period=period,events=x,exposure=2)
            for i,change in enumerate(values) for period,x in (("before",1),("after",change))]
    return dict(comparisons=["rate","gap"],before="winter",after="summer",
                confounders=["season"],exposure_unit="days",rows=rows)


@pytest.mark.parametrize("counts,direction", [([3,3,3],"increase"),([1,1,1],"unresolved"),([1,None],"missing")])
def test_claim_scope_and_disagreements(tmp_path,counts,direction):
    project(tmp_path,"Analyze paired rates",inputs={"observational":"panel.json"})
    put(tmp_path,"panel.json",panel(counts))
    key = approved(tmp_path)
    state = wf.run(tmp_path,key)
    data = json.loads((wf.directory(tmp_path,key)/"observational.json").read_bytes())
    assert data["decisions"]["rate"].get("direction","missing") == direction
    assert data["decisions"]["gap"]["status"] == "insufficient_evidence"
    for decision in ("revise","reject"):
        report = wf.review(tmp_path,key,"B",decision,"Check exclusions",state["evidence_digest"])
    summary = Path(report["report"]).read_text(encoding="utf-8")
    assert all(s in summary for s in ("../observational.json","exploratory","insufficient_evidence",
                                      "Descriptive association","revise","reject"))
    with pytest.raises(ValueError,match="disagreement"):
        wf.review(tmp_path,key,"C","accept","Looks fine",state["evidence_digest"])


def test_window_and_interpretation(tmp_path,capsys):
    project(tmp_path,"Analyze paired rates",inputs={"observational":"panel.json"})
    put(tmp_path,"panel.json",dict(panel([2,3]),after="unknown"))
    assert cli(tmp_path,"plan") == 2
    assert "needs_clarification" in capsys.readouterr().out
    with pytest.raises(ValueError):
        science.Panel.model_validate(dict(panel([2,3]), interpretation="causal"))


@pytest.mark.parametrize("overrides", [dict(required_files=["absent.py"]),dict(access_granted=False),dict(observations=None)])
def test_unavailable_replication(tmp_path,overrides):
    project(tmp_path,"Replicate a mean",inputs={"replication":"data.json"})
    put(tmp_path,"data.json",{**dict(observations=[1,2],target=1.5,tolerance=0),**overrides})
    key = approved(tmp_path)
    assert wf.run(tmp_path,key)["status"] == "blocked"
    result = json.loads((wf.directory(tmp_path,key)/"replication.json").read_bytes())
    assert result["next_action"] and "recomputed" not in result


def test_replication_disposition_and_provenance(tmp_path):
    project(tmp_path,"Replicate mean",inputs={"replication":"data.json"})
    put(tmp_path,"data.json",dict(observations=[2,4],target=2,tolerance=.1))
    key = approved(tmp_path)
    result = wf.run(tmp_path,key)
    with pytest.raises(ValueError,match="discrepancy"):
        wf.review(tmp_path,key,"B","accept","unchecked",result["evidence_digest"])
    report = wf.review(tmp_path,key,"B","revise","Trace original",result["evidence_digest"])
    body = Path(report["report"]).read_text(encoding="utf8")
    for field in ["observations_digest","standard_error","independent_mean","deviation","revise","implementation"]:
        assert field in body

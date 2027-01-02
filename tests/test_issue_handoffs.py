import json
from pathlib import Path

import pytest

from research_factory import workflow as wf, workflow_tools, workflow_science as science
from test_workflows import project, put, approved, cli
from research_factory.research_project import load
from test_issue_acceptance import panel


@pytest.mark.parametrize("choice",["stop","revise"])
def test_owner_can_halt_after_one_stage(tmp_path,choice):
    project(tmp_path,budget=2,stages=[dict(mode="evidence",source="corpus.json"),
                                     dict(mode="replication",source="sample.json",after=["evidence"])])
    put(tmp_path,"sample.json",dict(observations=[5,6],target=5.5,tolerance=0))
    key = approved(tmp_path)
    assert wf.run(tmp_path,key,1)["status"] == "paused"
    with pytest.raises(ValueError, match="researcher"):
        wf.decide(tmp_path,key,"someone else",choice,"Change question")
    assert cli(tmp_path,"decide","--digest",key,"--reviewer","A","--decision",choice,"--note","Check endpoint")==0
    with pytest.raises(ValueError,match="Withdrawn"):
        wf.run(tmp_path,key)
    folder = wf.directory(tmp_path,key)
    assert (folder/"evidence.json").exists() and not (folder/"replication.json").exists()
    assert json.loads((folder/"decision.json").read_bytes())["decision"] == choice


def test_denied_retrieval(tmp_path, monkeypatch):
    from research_factory import model_roles
    project(tmp_path,allow=["model","network","screen"],restricted=False)
    monkeypatch.setattr(workflow_tools.shutil,"which",lambda _: "stub")
    monkeypatch.setattr(model_roles,"invoke_role",lambda *_:pytest.fail("Unapproved retrieval"))
    operations = workflow_tools.inventory()
    assert operations["retrieval"]["boundary"] == "external"
    assert operations["python"]["execution"] == "discovery only"
    with pytest.raises(ValueError,match="retrieval"):
        workflow_tools.literature(tmp_path,dict(documents=[]),{})
    project(tmp_path,allow=["screen"])
    with pytest.raises(ValueError,match="Permission"):
        workflow_tools.literature(tmp_path,dict(documents=[dict(text="Local study")]),{})


def test_changed_permissions_and_logs(tmp_path):
    project(tmp_path, allow=["screen"])
    plan = wf.propose(tmp_path)
    step = wf.compile_plan(tmp_path)[1][0]
    cached = load(tmp_path)
    project(tmp_path, allow=[])
    with pytest.raises(ValueError,match="Permission"):
        workflow_tools.dispatch(tmp_path,cached,step,None,None)
    project(tmp_path,goal="Evaluate observations. password=topsecret")
    with pytest.raises(ValueError, match="credentials"):
        wf.propose(tmp_path)
    assert "topsecret" not in Path(plan["summary"]).read_text(encoding="utf8")


def test_locked_analysis_and_causal_language(tmp_path,capsys):
    project(tmp_path,"Was the paired improvement caused by service frequency?",
            inputs={"observational":"input.json"})
    put(tmp_path,"input.json",panel([2,1,1]))
    assert cli(tmp_path,"plan")==2
    assert "descriptive" in capsys.readouterr().out
    project(tmp_path,"Review paired changes",protocol="confirmatory",inputs={"observational":"input.json"})
    key = approved(tmp_path)
    put(tmp_path,"input.json",panel([2,3,1]))
    with pytest.raises(ValueError,match="changed"):
        wf.run(tmp_path,key)
    with pytest.raises(ValueError,match="Amend"):
        approved(tmp_path)


def test_replication_clean_reference_and_missing_data(tmp_path):
    project(tmp_path,"Replicate mean",inputs={"replication":"missing.json"})
    key = approved(tmp_path)
    assert wf.run(tmp_path,key)["status"]=="blocked"
    original = wf.directory(tmp_path,key)/"replication.json"
    prior = original.read_bytes()
    put(tmp_path,"missing.json",dict(observations=[.2,.4,.6],target=.4,tolerance=.0001,
                                    required_files=["method.txt"],source_version="fixture v1"))
    (tmp_path/"method.txt").write_text("Recalculate the arithmetic mean.")
    revised = approved(tmp_path)
    data = wf.run(tmp_path,revised)
    assert original.read_bytes() == prior and revised!=key
    report=wf.review(tmp_path,revised,"C","accept","Checked source version",data["evidence_digest"])
    body = Path(report["report"]).read_text(encoding="utf8")
    assert "fixture v1" in body and "independent_mean" in body and "method.txt" in body
    assert "pending" not in body
    (tmp_path/"method.txt").write_text("Modified")
    with pytest.raises(ValueError,match="changed"):
        wf.run(tmp_path,revised)


def test_outcome_denominators_and_sensitivity():
    facts = panel([3,3,3])
    facts["rows"].append({**facts["rows"][0],"unit":"other"})
    facts["rows"].append({**facts["rows"][0],"unit":"bad","exposure":0})
    facts["rows"].append({**facts["rows"][1],"unit":"bad"})
    result = science.analyze(science.Panel.model_validate(facts))["decisions"]["rate"]
    assert result["pairs"] == 3 and result["excluded_units"] == 2
    assert result["exclusions"] == {"missing_window":1,"missing_count_or_exposure":1}
    assert result["sensitivity"]["pooled_difference"] == 1
    assert result["leave_one_out_range"] == [1,1]
    assert result["ci95"] == [1,1]


def test_no_causal_signoff(tmp_path):
    project(tmp_path,"Describe paired changes", inputs={"observational":"panel.json"})
    put(tmp_path,"panel.json",panel([2,3,4]))
    key = approved(tmp_path)
    state = wf.run(tmp_path,key)
    with pytest.raises(ValueError,match="causal"):
        wf.review(tmp_path,key,"B","accept","The change was caused by the intervention.",state["evidence_digest"])


def test_replay_rejects_stale_receipt(tmp_path):
    project(tmp_path,"Recompute mean",inputs={"replication":"raw.json"})
    put(tmp_path,"raw.json",dict(observations=[-2,2],target=0,tolerance=0))
    key = approved(tmp_path)
    wf.run(tmp_path,key)
    folder = wf.directory(tmp_path,key)
    put(folder,"replication.receipt.json",dict(plan=key,digest="stale"))
    with pytest.raises(ValueError,match="artifact"):
        wf.run(tmp_path,key)

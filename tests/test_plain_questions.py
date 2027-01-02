"""Offline decision tests. Use neutral input names and keep the scoring key outside research.json."""
import json
import socket

import pytest

from research_factory import workflow as wf, workflow_tools, model_roles
from test_workflows import put
from test_issue_acceptance import panel
from test_capabilities import survey


def documents(verified, category=None):
    docs, rows = [], []
    for i, label in enumerate(["imported", "domestic", "imported"]):
        url = f"https://example.org/records/{i}"
        docs.append(dict(title=f"Record {i}", text="Synthetic ledger", url=url))
        rows.append(dict(source=url, locator="Page 1", cohort=f"batch{i}", comparison="series",
                         population="records", window="quarter", denominator=100, estimate=.2,
                         direct=True, verified=verified, reason="Reported separately", attributes={"category":label}))
    return dict(documents=docs, rows=rows, comparisons=["series"])


def labels():
    def pair(group):
        return [dict(attributes=dict(group=group, category=x), eligible=x=="domestic")
                for x in ("domestic","imported")]
    return dict(purpose="Domestic records only", fields=["category"],
                training=pair("training"), validation=pair("validation"))


def cases():
    ref = dict(observations=[9,12,15], target=12, tolerance=0)
    rate = panel([3,3,3])
    rate["comparisons"]=["rate"]
    missing = panel([3,3,3])
    for row in missing["rows"]:
        if row["period"]=="after":
            row["exposure"]=None
    return [
        ("water", "Can we confirm the reported average of meter readings?", [ref]),
        ("water", "Check the mean flow only if the reports directly cover the district.",
         [ref,documents(True)]),
        ("water", "Can we verify the reported consumption average?", [dict(ref, observations=None)]),
        ("library", "How did returns per day change between winter and summer?", [rate]),
        ("library", "Which records qualify for the domestic collections decision?", [documents(True)], labels()),
        ("library", "How did overdue rates change between winter and summer?", [missing]),
        ("manufacturing", "What is the chance of detecting a defect shift?",
         [dict(effects=[0,1], sample_size=100, seed=83, replicates=10000, precision=.005)]),
        ("manufacturing", "How did the share of rejected components change between A and B?", [survey(orchard=True)]),
        ("manufacturing", "Did the calibration cause the change in rates?", [rate]),
        ("archives", "Which sources directly address the requested collection?", [documents(True)]),
        ("archives", "How does the total number of catalogued items differ between A and B?",
         [survey("total", orchard=True)]),
        ("archives", "Does any report support the requested classification?", [documents(False)]),
    ]


# A gap earns credit only for a specific reason and an actionable next step.
def check(index, result):
    if index == 0:
        return result["recomputed"] == 12 and result["status"] == "match"
    if index == 1:
        return result["status"] == "match" and result["recomputed"] == 12
    if index == 2:
        return result["status"]=="blocked" and "recomputed" not in result and "observations" in result["next_action"]
    if index == 3:
        return result["decisions"]["rate"]["difference"]==1
    if index == 4:
        return [r["cohort"] for r in result["decisions"]["series"]["evidence"]]==["batch1"]
    if index == 5:
        item = result["decisions"]["rate"]
        return ("difference" not in item and item["status"]=="insufficient_evidence"
                and "exposure" in item["next_action"].lower())
    if index == 6:
        a,b=result["scenarios"]
        return .03<a["power"]<.07 and b["power"]>.99
    if index in (7,10):
        # The population counts are 276 and 18. Shares are .46 and .036.
        reference = -.424 if index==7 else -258
        return result["difference"]["point"]==pytest.approx(reference)
    item = result["decisions"]["series"]
    if index == 9:
        return item["direct_cohorts"]==3
    assert index==11
    return item["status"]=="insufficient_evidence" and item["next_action"] and not item["evidence"]


ROUTES = [
    ["replication"], ["evidence","replication"], ["replication"],
    ["observational"], ["evidence"], ["observational"],
    ["simulation"], ["estimation"], [], ["evidence"], ["estimation"], ["evidence"],
]


def brief(root, case, rounds):
    domain, question, files, *extras = case
    inputs = {}
    for i, payload in enumerate(files):
        inputs[f"item{i}"] = f"records{i}.json"
        put(root, inputs[f"item{i}"], payload)
    spec=dict(schema_version=1,revision="1",question=question,goal="Decide whether to release the result",
              author="Synthetic author",allow=["screen","statistics"],budget=2,inputs=inputs,skill_rounds=rounds)
    if extras:
        put(root,"examples.json",extras[0])
        spec["examples"]="examples.json"
    put(root,"research.json",spec)


@pytest.mark.parametrize("index", range(12))
@pytest.mark.parametrize("rounds", [0, 2])
def test_question(tmp_path, index, rounds, monkeypatch):
    def deny(*args, **kwargs):
        pytest.fail("Unapproved model or network call")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(model_roles, "invoke_role", deny)
    operations = []
    dispatch = workflow_tools.dispatch

    def trace(root, project, step, data, checkpoint):
        operations.append(step["stage"].mode)
        return dispatch(root, project, step, data, checkpoint)

    monkeypatch.setattr(workflow_tools, "dispatch", trace)
    brief(tmp_path,cases()[index],rounds)
    if index == 8:
        with pytest.raises(ValueError, match="Clarify"):
            wf.propose(tmp_path)
        assert not operations
        return
    draft=wf.propose(tmp_path)
    steps=draft["plan"]["steps"]
    assert [s["stage"]["mode"] for s in steps]==ROUTES[index]
    assert all(s["owner"] and s["skills"] and s["check"] for s in steps)
    assert not draft["plan"]["execution_authorized"] and not operations
    key=draft["digest"]
    if not rounds and index in (4,7,10):
        assert draft["status"]=="blocked"
        with pytest.raises(ValueError):
            wf.approve(tmp_path,key,"Reviewer","Check scope.")
        assert not operations
        return
    assert draft["status"]=="proposed"
    wf.approve(tmp_path,key,"Reviewer","Check local fixtures against references.")
    state=wf.run(tmp_path,key)
    assert operations==ROUTES[index]
    result=json.loads((wf.directory(tmp_path,key)/(operations[-1]+".json")).read_bytes())
    assert check(index,result)
    if index==2:
        assert state["status"]=="blocked"
    else:
        wf.review(tmp_path,key,"Reproducer","accept","Checked",state["evidence_digest"],
                  findings=state["findings"])
    if index in (4,7,10):
        put(tmp_path,"research.json",{**json.loads((tmp_path/"research.json").read_bytes()),"skill_rounds":0})
        reuse=wf.propose(tmp_path)
        assert reuse["status"]=="proposed"
        if index==4:
            assert reuse["plan"]["learning"]["attempts"]==[{"status":"reused"}]
        else:
            assert reuse["plan"]["steps"][0]["program_digest"]==steps[0]["program_digest"]


def test_eligibility_set_is_approved_locally(tmp_path):
    case = cases()[4]
    challenge = case[3]
    # Two categories can qualify. A third is a counterexample in each split.
    for split in ("training", "validation"):
        example = challenge[split][0]
        challenge[split].append(dict(attributes={**example["attributes"], "category":"regional"}, eligible=True))
    challenge["purpose"] = "Domestic and regional collections"
    records = case[2][0]["rows"]
    records[0]["attributes"]["category"] = "regional"
    brief(tmp_path, case, 2)
    draft=wf.propose(tmp_path)
    profile=draft["plan"]["learning"]["profile"]
    assert profile["rule"]=={"category":["domestic","regional"]}
    assert not list(wf._library(tmp_path))
    key=draft["digest"]
    wf.approve(tmp_path,key,"B","Verified labelled records")
    wf.run(tmp_path,key)
    data=json.loads((wf.directory(tmp_path,key)/"evidence.json").read_bytes())
    assert data["decisions"]["series"]["direct_cohorts"]==2
    # A revised held-out label prevents both reuse and new registration.
    challenge["validation"][-1]["eligible"]=False
    put(tmp_path,"examples.json",challenge)
    assert wf.propose(tmp_path)["status"]=="blocked"


def test_dependency_missing_direct_coverage(tmp_path):
    case = cases()[1]
    case[2][1]["rows"]=[]
    brief(tmp_path,case,0)
    plan=wf.propose(tmp_path)
    first,second=plan["plan"]["steps"]
    assert first["stage"]["mode"]=="evidence"
    assert second["stage"]["requires_direct"]=="series"
    wf.approve(tmp_path,plan["digest"],"B","Verify the coverage gate.")
    state=wf.run(tmp_path,plan["digest"])
    assert state["status"]=="blocked"
    folder=wf.directory(tmp_path,plan["digest"])
    blocked=json.loads((folder/"replication.json").read_bytes())
    assert blocked["status"]=="blocked" and "recomputed" not in blocked


@pytest.mark.parametrize("question", [
    "Which direction should we choose?", "Do not verify the reported mean.",
    "Check the mean only if the second source supports the change.",
    "Compute the mean or estimate the change in rates.",
    "Predict next year's average consumption.",
])
def test_request_clarification_before_dispatch(tmp_path,question):
    brief(tmp_path,("sample",question,[cases()[0][2][0]]),2)
    with pytest.raises(ValueError,match="Clarify"):
        wf.propose(tmp_path)
    assert not (tmp_path/"runs").exists()


def test_two_plausible_tables_need_researcher_selection(tmp_path):
    domain,question,inputs=cases()[0]
    brief(tmp_path,(domain,question,inputs*2),0)
    with pytest.raises(ValueError,match="Clarify"):
        wf.propose(tmp_path)


def test_unsafe_project_inputs_remain_inaccessible(tmp_path):
    brief(tmp_path,cases()[0],2)
    path=tmp_path/"research.json"
    put(tmp_path,path.name,{**json.loads(path.read_bytes()),"allow":[]})
    with pytest.raises(ValueError,match="Permission"):
        wf.propose(tmp_path)
    assert not (tmp_path/"runs").exists()

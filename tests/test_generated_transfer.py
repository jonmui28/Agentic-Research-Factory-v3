"""Fresh-input checks. Run the same sealed packet in two empty projects, then calculate the key."""
import json
import os
import random
from fractions import Fraction


import socket

import pytest

from research_factory import workflow as wf, workflow_tools, model_roles
from test_workflows import put
from test_plain_questions import brief, documents, labels
from test_issue_acceptance import panel


def generate(index, rng):
    values = rng.sample(range(2, 65), 6)
    if index == 0:
        return ("kilns", "Is the published average firing time accurate?",
                [dict(observations=values, target=sum(values)/6, tolerance=1e-9)])
    if index == 1:
        table = panel(values)
        table.update(comparisons=["rate"], before="trial", after="rollout", exposure_unit="hours")
        for row in table["rows"]:
            row["exposure"] = rng.randint(1, 20)
        return ("repair bench", "Did faults per hour rise following rollout?", [table])
    if index == 2:
        tables = documents(True)
        for row in tables["rows"]:
            row["verified"] = False
        return ("printing", "Check the average run length only if the sources directly address the edition.",
                [tables, dict(observations=values, target=sum(values)/6, tolerance=0)])
    if index == 3:
        catalog = documents(True)
        rule = labels()
        for split in ("training", "validation"):
            example = rule[split][0]
            rule[split].append(dict(attributes={**example["attributes"],"category":"regional"},eligible=True))
        rule["purpose"] = "Domestic and regional shipments"
        for row, tag in zip(catalog["rows"], ["regional","domestic","unknown"], strict=True):
            row["attributes"]["category"] = tag
        rng.shuffle(catalog["rows"])
        return ("customs", "Which records qualify for domestic and regional shipments?", [catalog], rule)
    if index == 4:
        return ("instrument logs", "Which average should we publish?", [
            dict(observations=values, target=11, tolerance=0),
            dict(observations=values[::-1], target=7, tolerance=0)])
    data = dict(first="east", second="west", estimand="share", sampling="uniform_without_replacement",
                rows=[dict(group=g, stratum=str(i), population=rng.randint(50,1200),
                           sample=30, positive=rng.randint(3,27))
                      for g in ["east","west"] for i in range(3)])
    return ("retail", "How does the proportion of returns differ between east and west?", [data])


def reference(index, case, answer, stages):
    table=case[2][0]
    if index==0:
        assert stages==["replication"]
        assert answer["recomputed"]==pytest.approx(float(sum(map(Fraction,table["observations"]))/6))
    elif index==1:
        assert stages==["observational"]
        total=sum((1 if r["period"]=="after" else -1)*Fraction(r["events"],r["exposure"]) for r in table["rows"])
        assert answer["decisions"]["rate"]["difference"]==pytest.approx(float(total/6))
    elif index==2:
        assert stages==["evidence","replication"]
        assert answer["status"]=="blocked" and "recomputed" not in answer
    elif index==3:
        assert stages==["evidence"]
        actual=answer["decisions"]["series"]
        assert sorted(e["cohort"] for e in actual["evidence"])==["batch0","batch1"]
    elif index==5:
        assert stages==["estimation"]
        def weighted(group):
            rows=[row for row in table["rows"] if row["group"]==group]
            return sum(Fraction(r["positive"],r["sample"])*r["population"] for r in rows)/sum(r["population"] for r in rows)
        assert answer["difference"]["point"]==pytest.approx(float(weighted("west")-weighted("east")))


@pytest.mark.parametrize("index", range(6))
def test_generated_packet(tmp_path,index,monkeypatch):
    def deny(*args,**kwargs):
        pytest.fail("Unexpected model or network call")
    monkeypatch.setattr(socket.socket,"connect",deny)
    monkeypatch.setattr(model_roles,"invoke_role",deny)
    seed = int(os.environ.get("FACTORY_TRIAL_SEED","48195"))
    case = generate(index,random.Random(seed+index))
    attempts = []
    for rounds in (0,2):
        root = tmp_path / str(rounds)
        root.mkdir()
        brief(root,case,rounds)
        if index==4:
            with pytest.raises(ValueError,match="Clarify"):
                wf.propose(root)
            assert not (root/"runs").exists()
            continue
        plan=wf.propose(root)
        if plan["status"]=="blocked":
            assert rounds==0 and index in (3,5)
            continue
        key=plan["digest"]
        wf.approve(root,key,"Fixture reviewer","Verify the local calculation.")
        outcome=wf.run(root,key)
        modes=outcome["results"]
        result=json.loads((wf.directory(root,key)/(modes[-1]+".json")).read_bytes())
        attempts.append((rounds,result,modes))
    expected = [] if index==4 else [2] if index in (3,5) else [0,2]
    assert [r for r,_,_ in attempts]==expected
    for _, result, modes in attempts:
        reference(index,case,result,modes)

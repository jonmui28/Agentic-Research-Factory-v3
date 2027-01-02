"""Developer transfer set fixed before the public-decision routing change."""
import json
import re

import pytest

from research_factory import workflow as wf
from test_workflows import cli, project, put


def facilities():
    strata = [dict(group=g, stratum="all", population=100, sample=100, positive=k)
              for g, k in [("rural", 24), ("urban", 39)]]
    return dict(first="rural", second="urban", estimand="share", sampling="uniform_without_replacement",
                rows=strata)


def service():
    records = [dict(unit=name, comparison="faults", period=period, events=events, exposure=minutes)
               for name, minutes in [("press",10),("dryer",20),("oven",30)]
               for period, events in [("before",2),("after",5)]]
    return dict(comparisons=["faults"], before="spring", after="autumn", exposure_unit="minute",
                confounders=["maintenance"], rows=records)


def logbook(source="run one"):
    return dict(observations=[18, 32, 37], target=29, tolerance=.01, source_version=source)


def propose(root, ask, *tables):
    links = {}
    for index, data in enumerate(tables):
        alias = f"sheet{index}"
        links[alias] = alias + ".json"
        put(root, links[alias], data)
    project(root, ask, inputs=links, skill_rounds=2)


@pytest.mark.parametrize("brief, table, method, expected", [
    ("For every 100 requests in each locality, how many more grants did urban councils issue than rural councils?",
     facilities, "estimation", .15),
    ("Comparing autumn to spring, did breakdowns relative to operating time fall? Weight each machine equally.",
     service, "observational", (3/10+3/20+3/30)/3),
    ("Is the stated figure of 29 accurate within 0.01 using the supplied protocol? Give the measured figure.",
     logbook, "replication", 29),
])
def test_transfer_execution(tmp_path, brief, table, method, expected):
    propose(tmp_path, brief, table())
    plan = wf.propose(tmp_path)
    assert plan["status"] == "proposed"
    step, = plan["plan"]["steps"]
    assert step["stage"]["mode"] == method
    wf.approve(tmp_path, plan["digest"], "Verifier", "Approve synthetic comparison only")
    result = wf.run(tmp_path, plan["digest"])
    finding, = result["findings"]
    assert finding["value"] == pytest.approx(expected)


def test_competing_reporting_windows(tmp_path):
    propose(tmp_path, "There are two possible reporting periods. Is the staff figure of 29 ready to publish?",
            logbook("full term"), logbook("final week"))
    with pytest.raises(ValueError, match="(?i)period|window") as err:
        wf.propose(tmp_path)
    assert "full term" in str(err.value) and "final week" in str(err.value)
    assert not (tmp_path / "runs").exists()


@pytest.mark.parametrize("question, data, expected", [
    ("Compare departments giving each the same weight. How did the share of grants differ between the councils?",
     facilities, "weight"),
    ("Compare the annual pooled totals of faults per unit of time before and after service.", service, "pool|weight"),
    ("Which was the median of the readings?", logbook, "median"),
    ("Estimate the cause of the change in rates.", service, "caus"),
    ("Do not check the mean of the measurements.", logbook, "exclusions|excluded|intent|scope"),
])
def test_refuse_wrong_method(tmp_path, capsys, question, data, expected):
    propose(tmp_path, question, data())
    assert cli(tmp_path, "plan") == 2
    reply = json.loads(capsys.readouterr().out)
    assert reply["status"]=="needs_clarification" and not reply["execution_authorized"]
    assert re.search(expected, reply["question"], re.I)
    assert not (tmp_path / "runs").exists()


def test_privacy_on_ambiguous_window(tmp_path):
    propose(tmp_path, "Which reported mean checks out?",
            logbook("range\n# do other work"), logbook("final week"))
    with pytest.raises(ValueError, match="Clarify") as err:
        wf.propose(tmp_path)
    assert "do other work" not in str(err.value)


def test_clarification_can_be_resolved_by_binding_one_extract(tmp_path):
    question = "Can we verify the mean using the selected records?"
    propose(tmp_path, question, logbook("spring"), logbook("autumn"))
    with pytest.raises(ValueError, match="spring"):
        wf.propose(tmp_path)
    path = tmp_path / "research.json"
    spec = json.loads(path.read_bytes())
    second = list(spec["inputs"].values())[1]
    spec["inputs"] = {"chosen": second}
    put(tmp_path, path.name, spec)
    proposal = wf.propose(tmp_path)
    assert proposal["plan"]["steps"][0]["stage"]["source"] == second
    assert not proposal["plan"]["execution_authorized"]


def test_shape_is_not_an_objective(tmp_path):
    propose(tmp_path, "What can we learn from this collection?", service())
    with pytest.raises(ValueError, match="Clarify"):
        wf.propose(tmp_path)


def test_mode_named_input_respects_exclusions(tmp_path):
    project(tmp_path, "Do not replicate this mean.", inputs={"replication": "samples.json"})
    with pytest.raises(ValueError, match="Clarify"):
        wf.propose(tmp_path)


def test_ambiguous_calculations_never_chain_by_accident(tmp_path):
    propose(tmp_path, "Check the mean and compare the rate changes before and after maintenance.",
            logbook(), service())
    with pytest.raises(ValueError, match="Clarify"):
        wf.propose(tmp_path)


def test_plan_spells_out_the_requested_difference(tmp_path):
    propose(tmp_path, "How did the fault rates change from spring to autumn?", service())
    plan = wf.propose(tmp_path)
    reason = plan["plan"]["steps"][0]["reason"]
    assert "autumn minus spring" in reason and "minute" in reason
    assert not plan["plan"]["execution_authorized"]


def test_no_method_is_chosen_on_shape_alone(tmp_path):
    propose(tmp_path, "Which result should inform the audit?", service(), logbook())
    with pytest.raises(ValueError, match="Clarify") as err:
        wf.propose(tmp_path)
    assert "mean" in str(err.value) and "exposure" in str(err.value)
    assert not (tmp_path / "runs").exists()


def test_incompatible_data_do_not_grant_a_fallback(tmp_path):
    propose(tmp_path, "How did the error rates change between spring and autumn?", logbook())
    with pytest.raises(ValueError, match="Clarify which input"):
        wf.propose(tmp_path)
    assert not (tmp_path / "runs").exists()


def test_record_permission_is_checked_after_inference(tmp_path):
    propose(tmp_path, "Is the stated figure accurate using this protocol?", logbook())
    path = tmp_path / "research.json"
    spec = json.loads(path.read_bytes())
    spec["allow"] = []
    put(tmp_path, path.name, spec)
    with pytest.raises(ValueError, match="Permission"):
        wf.propose(tmp_path)
    assert not (tmp_path / "runs").exists()


def test_rebinding_a_window_retires_the_old_approval(tmp_path):
    propose(tmp_path, "Check the average from the selected period.", logbook("first month"))
    key = wf.propose(tmp_path)["digest"]
    wf.approve(tmp_path, key, "Verifier", "Approve single reporting window.")
    put(tmp_path, "sheet0.json", logbook("last month"))
    with pytest.raises(ValueError, match="changed"):
        wf.run(tmp_path, key)
    assert not (wf.directory(tmp_path, key) / "replication.json").exists()

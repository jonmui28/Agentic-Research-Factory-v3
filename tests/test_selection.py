"""A new selection objective must survive role round-trips and control later decisions."""
import json
from unittest.mock import patch

import pytest

from research_factory.planning import draft_design
from research_factory.role_contracts import ScientificGoal, ResearchRequest
from research_factory.scientific_goal import goal_context
from research_factory.selection import SelectionRecord, selection_input, validate_selection

CONFIG = """
[scientific_goal]
target = "Predict transport"
unit = "seconds"
criterion = "Compare absolute errors against independently withheld values."
[scientific_goal.selection]
metric = "Holdout MAE"
direction = "minimize"
population = "Unused sites in the target region"
budget = 2
"""

def recipe():
    return dict(methods=["distance", "residual"], controls=["Frozen initial ranking and uniform sampling"],
                primary_metric="Holdout MAE", measurement_budget=2, stopping_rule="Stop after two.",
                selection_plan=dict(goal_link="Distance samples new regions.",
                alternative_goal="Finding a record would favor predicted speed.",
                first_method="distance", frozen_method="distance",
                freeze_procedure="Save the first two ranked IDs and model version before unblinding.",
                comparison="Report paired absolute errors over the identical untouched sites.",
                assumption="Distance identifies errors.", evidence="absolute_residual",
                operator="ge", threshold=2.0, alternate_method="residual",
                reversal_reason="Large residuals in nearby conditions challenge transfer."))

def reviewed(tmp_path):
    (tmp_path/"research-factory.toml").write_text(CONFIG)
    design=recipe()
    answer={"verdict":"ready","findings":[],"requested_changes":[],"unresolved_questions":[]}
    packet=ResearchRequest(question="Estimate time.",context="",constraints=[])
    with patch("research_factory.planning.invoke_role", side_effect=[
        {"question":"Estimate time.","hypotheses":[],"constraints":[],"open_questions":[]},
        design,dict(answer,verdict="revise",requested_changes=["Clarify coverage."]),
        {**design,"controls":["Locked full ranking and random IDs at equal cost."]},answer,
    ])as roles:
        _,rec=draft_design(packet,["distance","residual"],3,tmp_path,max_iterations=2)
    assert rec["status"]=="ready_for_review"
    assert [c.args[0] for c in roles.call_args_list]==[
        "research_intake","selection_designer","selection_reviewer","selection_designer","selection_reviewer"]
    for invocation in roles.call_args_list[1:]:
        assert invocation.args[1]["scientific_goal"]==goal_context(tmp_path)["scientific_goal"]
    assert roles.call_args_list[-2].args[1]["revision"]["previous_design"]==design
    return rec

def test_revised_design_is_bound_before_acquisition(tmp_path):
    rec=reviewed(tmp_path)
    frozen=SelectionRecord.from_review(rec,["a","b","c"],["b","a"])
    path=tmp_path/"baseline.json"
    sig=frozen.freeze(path)
    assert frozen.freeze(path)==sig
    assert frozen.choose([],None,sig)["method"]=="distance"
    assert frozen.choose(["b"],1.99,sig)["method"]=="distance"
    assert frozen.choose(["b"],2.0,sig)["method"]=="residual"
    assert frozen.choose(["b","c"],3.0,sig)["method"] is None
    for rows,x in [(["z"],0.),(["b","b"],0.),(["b"],None),([],1.),(["b"],float("nan")), (["b","a","c"],0.)]:
        with pytest.raises(ValueError):
            frozen.choose(rows,x,sig)
    frozen.frozen_order.reverse()
    with pytest.raises(ValueError):
        frozen.freeze(path)
    with pytest.raises(ValueError):
        frozen.choose(["b"],1.0,sig)
    assert json.loads(path.read_bytes())["frozen_order"]==["b","a"]


@pytest.mark.parametrize("update",[
    {"primary_metric":"Wrong question"},{"measurement_budget":1},{"controls":[]},
    {"alternate_method":"distance"},{"frozen_method":"residual"},{"alternate_method":"new method"},
    {"reversal_reason":" "},{"threshold":float("inf")},
])
def test_design_rejects_goal_drift_or_ineffective_trigger(tmp_path,update):
    (tmp_path/"research-factory.toml").write_text(CONFIG)
    objective=ScientificGoal.model_validate(goal_context(tmp_path)["scientific_goal"])
    record=recipe()
    for key,value in update.items():
        if key in record:
            record[key]=value
        else:
            record["selection_plan"][key]=value
    with pytest.raises(ValueError):
        validate_selection(objective,record)


def test_bad_review_and_unmatched_order(tmp_path):
    rec=reviewed(tmp_path)
    for order in [["a"],["a","a"],["b","x"]]:
        with pytest.raises(ValueError):
            SelectionRecord.from_review(rec,["a","b","c"],order)
    rec["review"]["verdict"]="revise"
    with pytest.raises(ValueError):
        SelectionRecord.from_review(rec,["a","b","c"],["a","b"])


def test_legacy_and_invalid_study(tmp_path):
    assert selection_input({})=={}
    assert selection_input({"scientific_goal":dict(target="A",unit="s",criterion="B")})=={}
    req=ResearchRequest(question="Transport?",context="",constraints=[])
    with patch("research_factory.planning.invoke_role")as role:
        for text in [CONFIG.replace("budget = 2","budget = 0"),CONFIG.replace("minimize","prefer"),CONFIG]:
            (tmp_path/"research-factory.toml").write_text(text)
            with pytest.raises(ValueError):
                draft_design(req,[],1,tmp_path)
        role.assert_not_called()

def test_review_drift_is_rejected(tmp_path):
    result = reviewed(tmp_path)
    result["scientific_goal"]["selection"]["direction"] = "maximize"
    with pytest.raises(ValueError, match="intake"):
        SelectionRecord.from_review(result, ["a", "b"], ["a", "b"])


def test_declared_rule_can_return_to_original_method(tmp_path):
    result = reviewed(tmp_path)
    baseline = SelectionRecord.from_review(result, ["a", "b", "c"], ["a", "b"])
    digest = baseline.freeze(tmp_path / "ordering.json")
    assert baseline.choose(["b"], 3, digest)["triggered"]
    assert not baseline.choose(["b"], 1, digest)["triggered"]
    with pytest.raises(ValueError):
        baseline.choose(["a"], True, digest)

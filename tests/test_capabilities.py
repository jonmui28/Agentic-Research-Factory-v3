"""Synthetic tests. Reviewer names here are fixtures, never research approvals."""
import json

import pytest

from research_factory import executable_skills as skills, workflow as wf, workflow_compiler as compiler
from research_factory.capability_contracts import Claim, Program, Survey
from research_factory.research_project import load
from research_factory.skill_history import status, transfer
from test_workflows import cli, project, put


def survey(scale="share", orchard=False):
    first, second = ("A", "B") if orchard else ("1890", "1910")
    data = ([(120, 30, 9), (480, 60, 30), (400, 40, 1), (100, 25, 2)] if orchard else
            [(30, 20, 18), (270, 20, 4), (90, 20, 18), (510, 20, 1)])
    return dict(first=first, second=second, estimand=scale, sampling="uniform_without_replacement",
                rows=[dict(group=first if i < 2 else second, stratum=str(i % 2),
                           population=N, sample=n, positive=x) for i, (N, n, x) in enumerate(data)])


def need(**kw):
    return {**dict(objective="Estimate change", capability="estimation@1", input_key="sample",
                   expected_output="contrast", verification="Recalculate", route_steps=[], needs="procedure"), **kw}


def setup(root, **kw):
    spec = dict(question="Unrelated words like replication and simulation", inputs={"sample": "data.json"},
                skill_rounds=2, requirements=[need()])
    project(root, **{**spec, **kw})
    put(root, "data.json", survey())


def execute(root, **options):
    key = wf.propose(root, **options)["digest"]
    wf.approve(root, key, "Fixture B", "Synthetic check")
    state = wf.run(root, key)
    result = json.loads((wf.directory(root, key) / "estimation.json").read_bytes())
    return key, state, result


def accept(root):
    key, state, result = execute(root)
    assert state["status"] == "awaiting_review"
    review = wf.review(root, key, "Fixture C", "accept", "Checked", state["evidence_digest"])
    return result, review


def test_newspaper_claim_correction_and_review(tmp_path):
    claims = [dict(field=["second", "point"], value=.17875), dict(field=["first", "point"], value=.27)]
    setup(tmp_path, stages=[dict(mode="estimation", source="data.json", claims=claims)], requirements=[])
    key, state, result = execute(tmp_path)
    assert state["status"] == "blocked"
    wrong, right = result["numeric_checks"]
    assert wrong["computed"] == pytest.approx(.1775) and wrong["status"] == "rejected"
    assert right["status"] == "verified"
    assert result["calculated_status"] == "inconclusive"
    assert result["difference"] == pytest.approx(dict(point=-.0925, low=-.43, high=.29))
    with pytest.raises(ValueError, match="Incomplete"):
        wf.review(tmp_path, key, "Fixture C", "accept", "Checked", state["evidence_digest"])
    assert status(tmp_path, "share")["accepted_inputs"] == 0


@pytest.mark.parametrize("field", [["missing"], ["a", -1], ["a", 12], ["a", 0], ["b"]])
def test_invalid_claims_fail_closed(field):
    assert wf._check_claim({"a": [True], "b": "1"}, Claim(field=field, value=1), "hash")["status"] == "rejected"


def test_repair_and_reuse(tmp_path):
    setup(tmp_path)
    def developer(scale, previous, failures):
        spec = skills.folder(tmp_path, scale) / "verification-suite.json"
        assert len(json.loads(spec.read_bytes())) == 5
        if previous is None:
            return skills.synthesize(scale, None, []).model_copy(update={"point": ["positive", "sum"]})
        assert "unequal_weights.point" in failures
        return skills.synthesize(scale, previous, failures)
    outcome = skills.develop(tmp_path, load(tmp_path), "share", developer=developer)
    assert outcome["status"] == "verified" and len(outcome["attempts"]) == 2
    assert skills.develop(tmp_path, load(tmp_path), "share", developer=lambda *_: pytest.fail())["status"] == "reused"
    plan = wf.propose(tmp_path)
    assert plan["plan"]["steps"][0]["program_digest"] == outcome["digest"]
    key = plan["digest"]
    wf.approve(tmp_path, key, "Fixture B", "Reviewed")
    package = skills.registered(tmp_path, "share")
    package["operation"] = "network"
    put(skills.folder(tmp_path, "share"), "skill.json", package)
    with pytest.raises(ValueError, match="Modified skill"):
        wf.run(tmp_path, key)


def test_limits_and_no_ambient_permissions(tmp_path):
    setup(tmp_path, skill_rounds=0)
    assert wf.propose(tmp_path)["status"] == "blocked"
    assert status(tmp_path, "share")["level"] == 0
    setup(tmp_path)
    with pytest.raises(ValueError, match="Permission"):
        wf.propose(tmp_path, model=True)
    with pytest.raises(ValueError):
        Program(point=["exec"], low=["lower"], high=["upper"])
    invalid = Program(point=["div"], low=["sum"], high=["upper"])
    trial = skills.develop(tmp_path, load(tmp_path), "share", developer=lambda *_: invalid)
    assert len(trial["attempts"]) == 2 and trial["status"] == "blocked"
    assert not skills.registered(tmp_path, "share") and status(tmp_path, "share")["level"] == 1
    with pytest.raises(ValueError):
        Survey.model_validate({**survey(), "sampling": "convenience"})


def test_typed_gaps_and_partial_scope(tmp_path):
    setup(tmp_path, requirements=[need(), need(needs="evidence"), need(needs="decision"), need(needs="permission"),
                                 need(needs="infeasible"), need(capability="custom@2"), need(needs="protocol")])
    item = wf.propose(tmp_path, partial=True)
    assert [r["status"] for r in item["plan"]["requirements"]] == [
        "ready_for_planning", "requires_evidence", "requires_clarification", "requires_authorization",
        "infeasible", "requires_development", "protocol_only"]
    assert not skills.registered(tmp_path, "share")
    with pytest.raises(ValueError, match="open questions"):
        wf.approve(tmp_path, item["digest"], "B", "review")
    setup(tmp_path, allow=[])
    assert wf.propose(tmp_path)["plan"]["requirements"][0]["status"] == "requires_authorization"
    setup(tmp_path, requirements=[need(), need(needs="evidence")])
    assert wf.propose(tmp_path)["status"] == "blocked"
    assert wf.propose(tmp_path, partial=True)["status"] == "proposed"


def test_live_role_contract_and_year_order(tmp_path, monkeypatch):
    setup(tmp_path, inputs={}, requirements=[], restricted=False, allow=["model", "network", "statistics"],
          references=["notes.txt"])
    (tmp_path / "notes.txt").write_text("Counts in context")
    draft = dict(survey={**survey(), "first": "1910", "second": "1890"}, assumptions=[],
                 contrasts=[], requirements=[need(input_key="survey")])
    def role(name, packet, trace):
        assert name == "workflow_compiler" and packet["available_inputs"] == []
        return draft
    monkeypatch.setattr(compiler, "invoke_role", role)
    key = compiler.discover(tmp_path)["blueprint"]
    proposal = wf.propose(tmp_path, blueprint=key)
    assert proposal["plan"]["steps"][0]["design"]["direction"] == "1910 minus 1890"
    assert proposal["plan"]["assumptions"]
    (tmp_path / "notes.txt").write_text("Updated counts")
    with pytest.raises(ValueError, match="Stale"):
        wf.propose(tmp_path, blueprint=key)
    setup(tmp_path, revision="changed")
    with pytest.raises(ValueError, match="Stale"):
        wf.propose(tmp_path, blueprint=key)


def test_explicit_cross_project_review(tmp_path):
    target = tmp_path / "orchard"
    target.mkdir()
    setup(tmp_path)
    setup(target, skill_rounds=0)
    put(target, "data.json", survey(orchard=True))
    first, _ = accept(tmp_path)
    assert status(tmp_path, "share")["level"] == 2
    setup(tmp_path, revision="2")
    accept(tmp_path)
    assert status(tmp_path, "share")["accepted_inputs"] == 1
    data = survey()
    data["rows"][0]["positive"] = 17
    put(tmp_path, "data.json", data)
    accept(tmp_path)
    assert status(tmp_path, "share")["level"] == 3
    with pytest.raises(ValueError, match="Independent"):
        transfer(tmp_path, target, "share", "A", "Fits")
    assert cli(target, "import-skill", "--estimand", "share", "--from-project", str(tmp_path),
               "--reviewer", "Transfer reviewer", "--note", "Same sampling assumptions") == 0
    assert status(target, "share")["level"] == 2
    second, _ = accept(target)
    assert second["skill"] == first["skill"]
    assert second["difference"]["point"] == pytest.approx(-.424)
    assert second["status"] == "decrease"
    assert status(target, "share")["level"] == 4
    assert cli(target, "skill-status", "--estimand", "share") == 0
    assert "1890" not in json.dumps(skills.registered(target, "share"))


def test_total_and_actual_data_disagreement(tmp_path, monkeypatch):
    setup(tmp_path)
    put(tmp_path, "data.json", survey("total"))
    result, _ = accept(tmp_path)
    assert result["first"]["point"] == 81 and result["second"]["point"] == 106.5
    monkeypatch.setattr(skills.verifier, "failures", lambda *_: ["low"])
    with pytest.raises(ValueError, match="recalculation"):
        skills.apply_verified(tmp_path, Survey.model_validate(survey("total")), result["skill"])


def test_design_only_no_execution(tmp_path):
    comparison = dict(decision="Can guidance help?", arms=["regional", "global"],
                      controls=["candidate set", "same mapping prefix", "cost"],
                      varies=["next selection rule"], change_rule="Compare paired next gains",
                      unresolved="Net acquisition cost", rivals=[
                          dict(explanation="Useful guidance", prediction="Larger gains"),
                          dict(explanation="No guidance", prediction="No larger gains")])
    setup(tmp_path, requirements=[need(needs="protocol", capability="discrimination@1")], contrasts=[comparison])
    item = wf.propose(tmp_path)
    plan = item["plan"]
    assert item["status"] == "protocol_only" and not plan["steps"] and not plan["contrasts"][0]["issues"]
    assert wf.propose(tmp_path)["digest"] == item["digest"]
    with pytest.raises(ValueError, match="Protocol only"):
        wf.approve(tmp_path, item["digest"], "B", "Reviewed")
    comparison["varies"].append("cost")
    comparison["rivals"][1]["prediction"] = "Larger gains"
    setup(tmp_path, contrasts=[comparison])
    assert len(wf.propose(tmp_path)["plan"]["contrasts"][0]["issues"]) == 3


def test_independent_contrast_rejects_inverted_effect():
    groups = skills.verifier.reference(Survey.model_validate(survey()).groups(), "share")
    with pytest.raises(ValueError, match="interpretation"):
        skills.verifier.check_contrast(dict(point=.0925, low=-.29, high=.43), "inconclusive", groups)


def test_model_developer_packet_and_no_reinvocation(tmp_path, monkeypatch):
    from research_factory import model_roles
    setup(tmp_path, restricted=False, allow=["statistics", "model", "network"])
    calls = []

    def role(name, packet, trace):
        assert name == "capability_developer" and set(packet) == {"estimand", "previous", "failures"}
        assert "1890" not in json.dumps(packet)
        calls.append(packet)
        assert (skills.folder(tmp_path, "share") / "verification-suite.json").is_file()
        program = skills.synthesize("share", None, []).model_dump()
        if len(calls) == 1:
            program["low"] = ["lower", "sum"]
        else:
            assert packet["failures"] and packet["previous"]
        return program

    monkeypatch.setattr(model_roles, "invoke_role", role)
    _, state, result = execute(tmp_path, model=True)
    assert state["status"] == "awaiting_review" and result["independent_check"] == "passed"
    assert len(calls) == 2
    wf.propose(tmp_path, model=True)
    assert len(calls) == 2


def test_partial_cannot_skip_a_missing_procedure_input(tmp_path):
    setup(tmp_path, requirements=[need(), need(capability="evidence@1", input_key="absent",
                                              expected_output="coverage")])
    assert wf.propose(tmp_path, partial=True)["status"] == "blocked"
    assert not skills.registered(tmp_path, "share")


@pytest.mark.parametrize("scale", ["total", "share"])
def test_repeated_unseen_inputs(scale):
    import random
    rng = random.Random(501)
    cases = []
    for _ in range(20):
        groups = [[], []]
        for group in groups:
            for _ in range(rng.randint(1, 5)):
                size = rng.randint(1, 4000)
                n = rng.randint(1, min(size, 50))
                group.append(dict(population=size, sample=n, positive=rng.randint(0, n)))
        cases.append(dict(id=str(len(cases)), groups=groups, expected=skills.verifier.reference(groups, scale)))
    assert not skills.check(skills.synthesize(scale, None, []), cases)

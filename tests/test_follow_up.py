import argparse
import hashlib
import json

import pytest

from research_factory import analysis_contract, follow_up, locust_python, proposals
from research_factory.model_roles import save_role_record


@pytest.fixture
def example(tmp_path, monkeypatch):
    evidence = tmp_path / "evidence.json"
    save_role_record(evidence, {"schema_version": 1, "source": "replay", "question": "Does the effect persist?",
                                "remaining_measurements": 1, "context": {}, "actions": [],
                                "evidence": [{"id": "before", "kind": "measurement", "details": {"count": 2}}]})
    proposal = tmp_path / "proposal.json"
    save_role_record(proposal, {"status": "ready_for_review",
                                 "snapshot_sha256": proposals._digest(proposals.read_replay(evidence)),
                                 "analysis": {"findings": []}, "analysis_review": {"verdict": "accept"},
                                 "decision": {"action": "propose", "candidate_id": None, "question": None,
                                              "rationale": "Check stability", "evidence_ids": ["before"],
                                              "expected_outcomes": ["Stable", "Unstable"],
                                              "method_proposal": {"description": "Recalculate", "measurement_cost": 1}}})
    design = {"status": "ready_for_review", "design": {"methods": ["Recalculate"]}, "review": {"verdict": "ready"}}
    monkeypatch.setattr(follow_up.planning, "draft_design", lambda *args, **kwargs: (None, design))
    monkeypatch.setattr(follow_up, "invoke_role", lambda *args: {"script": "print('review this')\n"})
    data = tmp_path / "data.csv"
    data.write_text("data\n1\n", encoding="utf-8")
    profile = tmp_path / "locust.json"
    save_role_record(profile, dict(host="locust", user="research", account="research", partition="batch",
                                   qos="normal", python="venv/bin/python", minutes=5, memory_mb=1024))
    folder = tmp_path / "output"
    return proposal, data, profile, folder


def test_final_job_keeps_original_question_through_follow_up_intake(example, monkeypatch):
    proposal, data, profile, folder = example
    draft = follow_up.planning.draft_design

    def capture(request, *args, **kwargs):
        assert request.question == "Recalculate"
        assert "Original research question: Does the effect persist?" in request.constraints
        assert any(item.startswith("Final experiment review:") for item in request.constraints)
        return draft(request, *args, **kwargs)

    monkeypatch.setattr(follow_up.planning, "draft_design", capture)
    assert follow_up.prepare(proposal, data, "One column", profile, folder) == 0


def test_follow_up_waits_for_exact_job_approval(example, monkeypatch):
    proposal, data, profile, folder = example
    monkeypatch.setattr(locust_python, "_submit", lambda *args: pytest.fail("Submitted unapproved Python"))
    assert follow_up.prepare(proposal, data, "One column", profile, folder) == 0
    with pytest.raises(ValueError, match="Approve the exact Locust job"):
        follow_up.finish(proposal, folder)
    staged = folder / "job" / data.name
    staged.write_text("data\n2\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inputs differ"):
        follow_up.finish(proposal, folder)


def test_drafted_checks_bind_follow_up_to_the_reviewed_design(example, monkeypatch):
    proposal, data, profile, folder = example
    reviewed = data.with_name("reviewed.json")
    design = {"status": "ready_for_review", "design": {"methods": ["Recalculate"]}, "review": {"verdict": "ready"}}
    save_role_record(reviewed, design)
    fixture = data.with_name("fixture.csv")
    fixture.write_text("data\n2\n", encoding="utf-8")
    suite = data.with_name("suite.json")
    save_role_record(suite, {"schema_version": 1, "cases": [{"id": "known", "data": fixture.name,
                                                            "expected": {"count": 1}}]})
    save_role_record(suite.with_name("check-design.json"), {"design_sha256": follow_up.sha256_file(reviewed),
        "suite_sha256": follow_up.sha256_file(suite), "fixture_sha256": {fixture.name: follow_up.sha256_file(fixture)}})
    wrong_design = reviewed.with_name("changed.json")
    save_role_record(wrong_design, {**design, "design": {"methods": ["Fit a model"]}})
    monkeypatch.setattr(follow_up.planning, "draft_design", lambda *args, **kwargs: pytest.fail("Redrafted the design"))
    rejected = folder.with_name("rejected")
    with pytest.raises(ValueError, match="same reviewed design"):
        follow_up.prepare(proposal, data, "One column", profile, rejected,
                          verification_path=suite, reviewed_design=wrong_design)
    assert not rejected.exists()
    assert follow_up.prepare(proposal, data, "One column", profile, folder,
                             verification_path=suite, reviewed_design=reviewed) == 0
    assert (folder / "design.json").read_bytes() == reviewed.read_bytes()
    assert (folder / "job" / fixture.name).read_bytes() == fixture.read_bytes()


def test_reference_code_is_used_as_drafting_context_only(example, monkeypatch):
    proposal, data, profile, folder = example
    reference = data.with_name("baseline.py")
    reference.write_text("BASELINE = 7\n", encoding="utf-8", newline="\n")

    def draft(role, payload, _trace):
        assert role == "measurement_integrator"
        sources = {source["path"]: source["content"] for source in payload["sources"]}
        assert sources["baseline-implementation.py"] == "BASELINE = 7\n"
        assert data.name not in sources
        assert json.loads(sources["csv-schema.json"]) == {"columns": [{"name": "data"}]}
        return {"script": "print('review this')\n"}

    monkeypatch.setattr(follow_up, "invoke_role", draft)
    follow_up.prepare(proposal, data, "One column", profile, folder, reference_code=reference)
    manifest = json.loads((folder / "job/job.json").read_bytes())
    assert manifest["script"] == "verify.py"
    assert manifest["inputs"] == [data.name, "request.json", "compute.py"]
    reference.write_text("BASELINE = 8\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="different proposal or data file"):
        follow_up.prepare(proposal, data, "One column", profile, folder, reference_code=reference)


def collected_result(folder, *, job_name="job", **fields):
    job = folder / job_name / "job.json"
    job_profile = job.with_name("profile.json")
    plan, _, _, fingerprint = locust_python._read_job(job, job_profile)
    locust_python.command(argparse.Namespace(job=job, ssh_profile=job_profile, locust_action="approve",
                                              phrase="APPROVE " + plan["plan_id"]))
    suffix = hashlib.sha256(json.dumps(fingerprint, sort_keys=True).encode()).hexdigest()[:16]
    returned = job.parent / f"locust-{plan['plan_id']}-{suffix}"
    returned.mkdir()
    result = returned / "results.json"
    save_role_record(result, {"schema_version": 1, "measurement_id": plan["plan_id"], "observations": {"count": 2}, **fields})
    save_role_record(returned / "_receipt.json", {"slurm_job_id": "123", "outputs": {
        "results.json": follow_up.sha256_file(result)}})
    return plan, returned


CHECKS = [{"key": "count", "source": {"evidence_id": "before", "path": ["count"]}, "abs_tol": 0.01}]


@pytest.mark.parametrize("baseline", [{}, {"count": 3}, {"count": True}])
def test_baseline_gate_blocks_synthesis(example, monkeypatch, baseline):
    proposal, data, profile, folder = example
    follow_up.prepare(proposal, data, "One column", profile, folder, checks=CHECKS)
    _, returned = collected_result(folder, baseline_observations=baseline)
    monkeypatch.setattr(proposals, "propose", lambda *args: pytest.fail("Analyzed an unchecked result"))
    assert follow_up.finish(proposal, folder) == 2
    report = json.loads((returned / "baseline-checks.json").read_bytes())
    assert report["status"] == "failed" and report["checks"][0]["expected"] == 2
    assert not (folder / "final-evidence.json").exists()


def test_collection_rejects_changed_source(tmp_path):
    script = tmp_path / "compute.py"
    script.write_bytes(b"print(1)")
    before = hashlib.sha256(script.read_bytes()).hexdigest()
    script.write_bytes(b"print(2)")
    with pytest.raises(ValueError, match="changed during collection"):
        follow_up._review_source(script, "measurement1", before)


def test_follow_up_reuses_collected_result_and_exhausts_budget(example, monkeypatch):
    proposal, data, profile, folder = example
    follow_up.prepare(proposal, data, "One column", profile, folder, checks=CHECKS)
    plan, _ = collected_result(folder, baseline_observations={"count": 2.009})
    monkeypatch.setattr(locust_python, "_submit", lambda *args: pytest.fail("Resubmitted a collected job"))

    def finish_analysis(read, root):
        evidence = read()
        assert evidence.remaining_measurements == 0 and not evidence.actions
        assert [item.id for item in evidence.evidence] == ["before", plan["plan_id"]]
        assert evidence.evidence[-1].details["baseline_checks"]["status"] == "passed"
        script = evidence.context["follow_up"]["analysis_script"]
        assert script["evidence_id"] == plan["plan_id"]
        expected = (folder / "job" / "compute.py").read_bytes()
        assert script["source"] == expected.decode("utf-8-sig")
        assert script["sha256"] == hashlib.sha256(expected).hexdigest()
        final = {"status": "ready_for_review", "snapshot_sha256": proposals._digest(evidence),
                 "analysis_review": {"verdict": "accept"}}
        path = root / "first" / "proposal.json"
        path.parent.mkdir(parents=True)
        save_role_record(path, final)
        return path, final

    (folder.parent / "research-factory.toml").write_text("[project]\n")
    published = []

    def upload(root, series, result, receipt, review):
        assert root == folder.parent
        assert receipt.name == "_receipt.json" and result.name == "results.json"
        assert review == {"verdict": "accept"}
        published.append(series)
        if len(published) == 1:
            raise RuntimeError("temporary outage")
        return "saved-run"

    monkeypatch.setattr(follow_up, "publish_reviewed_result", upload)
    monkeypatch.setattr(proposals, "propose", finish_analysis)
    with pytest.raises(RuntimeError, match="temporary outage"):
        follow_up.finish(proposal, folder)
    monkeypatch.setattr(proposals, "propose", lambda *args: pytest.fail("Repeated an accepted final analysis"))
    assert follow_up.finish(proposal, folder) == 0
    assert len(published) == 2 and published[0] == published[1]


def test_failed_scientific_check_blocks_analysis_and_grants_one_approved_repair(example, monkeypatch):
    proposal, data, profile, folder = example
    (data.parent / "control.csv").write_text("data\n2\n", encoding="utf-8")
    suite = data.parent / "suite.json"
    save_role_record(suite, {"schema_version": 1, "cases": [
        {"id": "control", "data": "control.csv", "expected": {"count": 9876}},
    ]})
    assert follow_up.prepare(proposal, data, "One column", profile, folder, verification_path=suite) == 0
    failure = {"status": "failed", "cases": [{"id": "control", "issues": [
        {"metric": "count", "reason": "missing_or_incorrect"},
    ]}]}
    collected_result(folder, scientific_verification=failure)
    monkeypatch.setattr(proposals, "propose", lambda *args: pytest.fail("Analyzed failed scientific output"))
    assert follow_up.finish(proposal, folder) == 2
    assert not (folder / "final-evidence.json").exists()

    def draft(role, payload, _trace):
        sources = {source["path"]: source["content"] for source in payload["sources"]}
        assert role == "measurement_integrator"
        assert json.loads(sources["verification-failure.json"]) == failure
        assert json.loads(sources["csv-schema.json"]) == {"columns": [{"name": "data"}]}
        assert "9876" not in str(sources) and "control.csv" not in str(sources)
        return {"script": "print('review this repair')\n"}

    monkeypatch.setattr(follow_up, "invoke_role", draft)
    assert follow_up.repair(proposal, folder) == 0
    with pytest.raises(ValueError, match="Approve the exact Locust job"):
        follow_up.finish(proposal, folder)
    with pytest.raises(ValueError, match="single repair already exists"):
        follow_up.repair(proposal, folder)
    checked = {"status": "passed", "cases": [{"id": "control", "issues": []}]}
    collected_result(folder, job_name="job-repair", scientific_verification=checked)

    def accepted(read, root):
        assert read().evidence[-1].details["result"]["scientific_verification"] == checked
        return root / "proposal.json", {"status": "ready_for_review"}

    monkeypatch.setattr(proposals, "propose", accepted)
    assert follow_up.finish(proposal, folder) == 0


def test_csv_metadata_is_bound_to_the_header_and_both_model_handoffs(example, monkeypatch):
    proposal, data, profile, folder = example
    metadata = data.with_name("schema.json")
    schema = {"columns": [{"name": "data", "type": "number", "unit": "kWh"}]}
    save_role_record(metadata, {"columns": [{"name": "outcome"}]})
    with pytest.raises(ValueError, match="exact header"):
        follow_up.prepare(proposal, data, "One column", profile, folder, csv_metadata=metadata)
    save_role_record(metadata, schema)
    names = []

    def draft(role, payload, trace):
        sources = {source["path"]: source["content"] for source in payload["sources"]}
        assert json.loads(sources["csv-schema.json"]) == schema
        names.append("previous.py" in sources)
        return {"script": "print('review this')\n"}

    monkeypatch.setattr(follow_up, "invoke_role", draft)
    follow_up.prepare(proposal, data, "One column", profile, folder, csv_metadata=metadata)
    assert json.loads((folder / "job/request.json").read_bytes())["inputs"]["csv_schema"] == schema
    problem = {"status": "failed", "reason": "program_failed", "expected_header": ["data"], "observed_header": ["data"]}
    collected_result(folder, execution_failure=problem)
    assert follow_up.finish(proposal, folder) == 2
    assert follow_up.repair(proposal, folder) == 0
    assert names == [False, True]
    assert json.loads((folder / "job-repair/request.json").read_bytes())["inputs"]["csv_schema"] == schema


def test_contract_carries_baseline_and_blocks_then_repairs_drift(example, monkeypatch):
    proposal, data, profile, folder = example
    original = folder.with_name("original")
    assert follow_up.prepare(proposal, data, "One column", profile, original) == 0
    collected_result(original)
    original_design = original / "design.json"
    # This original job binds the exact design, so use a complete design in
    # a standalone approved run rather than replacing its signed design.
    assert json.loads(original_design.read_bytes())["review"]["verdict"] == "ready"
    recorded_design = data.with_name("baseline-design.json")
    save_role_record(recorded_design, {"status": "ready_for_review", "review": {"verdict": "ready"}, "design": {
        "methods": ["Count the rows"], "controls": ["Keep the archived cohort"], "primary_metric": "Count",
        "measurement_budget": 1, "stopping_rule": "Stop after the approved comparison."
    }})
    frozen = folder.with_name("frozen")
    spec = data.with_name("spec.json")
    save_role_record(spec, {"input_encoding": "Scientific-notation CSV values",
        "cohort": "All observed, original rows", "estimator": "Count rows",
        "held_fixed": ["All original rows"], "change": "Run an alternate summary", "metrics": [{"key": "count"}]})
    with pytest.raises(ValueError, match="original design differs"):
        analysis_contract.freeze(original / "job/job.json", recorded_design, spec, frozen)
    baseline_run = folder.with_name("baseline-run")
    assert follow_up.prepare(proposal, data, "One column", profile, baseline_run,
                             reviewed_design=recorded_design) == 0
    collected_result(baseline_run)
    analysis_contract.freeze(baseline_run / "job/job.json", recorded_design, spec, frozen)
    manifest = frozen / analysis_contract.MANIFEST
    calls = []

    def draft(role, payload, trace):
        sources = {source["path"]: source["content"] for source in payload["sources"]}
        contract = json.loads(sources[analysis_contract.MANIFEST])
        assert contract["scope"]["cohort"] == "All observed, original rows"
        assert contract["required_baseline_metrics"] == ["count"]
        assert "expected" not in sources[analysis_contract.MANIFEST]
        assert sources[analysis_contract.SOURCE] == "print('review this')\n"
        calls.append("previous.py" in sources)
        return {"script": "print('review this')\n"}

    monkeypatch.setattr(follow_up, "invoke_role", draft)
    assert follow_up.prepare(proposal, data, "One column", profile, folder, continuity_path=manifest) == 0
    staged = folder / "job" / analysis_contract.SOURCE
    assert staged.read_bytes() == (frozen / analysis_contract.SOURCE).read_bytes()
    collected_result(folder, baseline_observations={"count": 3})
    approved_source = staged.read_bytes()
    staged.write_text("print('different baseline')\n", encoding="utf-8")
    with pytest.raises(ValueError, match="inputs differ"):
        follow_up.finish(proposal, folder)
    staged.write_bytes(approved_source)
    monkeypatch.setattr(proposals, "propose", lambda *args: pytest.fail("Interpreted a drifted baseline"))
    assert follow_up.finish(proposal, folder) == 2
    assert follow_up.repair(proposal, folder) == 0
    assert calls == [False, True]

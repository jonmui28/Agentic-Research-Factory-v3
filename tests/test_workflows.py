"""Offline cross-domain acceptance tests using synthetic records only."""
import json
from dataclasses import replace
from pathlib import Path

import pytest

from research_factory import methods, workflow as wf, workflow_tools as tools
from research_factory import workflow_science as science
from research_factory.cli import build_parser
from research_factory.research_project import inside, load, request_for_planning
from test_workflow_compat import sample_campaign


def put(root, name, data):
    (root / name).write_text(json.dumps(data), encoding="utf-8")


def project(root, question="Which evidence applies?", **kw):
    spec = dict(schema_version=1, question=question, goal="Inform a decision", revision="1", author="A",
                allow=["screen", "statistics"], inputs={"evidence": "corpus.json"})
    put(root, "research.json", {**spec, **kw})
    put(root, "corpus.json", corpus())


def corpus():
    doc = dict(title="Example", text="Synthetic cohort results", url="https://example.org/1")
    row = dict(source=doc["url"], locator="Table 2", cohort="a", comparison="bone", population="sample",
               window="year 1", denominator=100, estimate=.2, direct=True, verified=True,
               reason="Reported separately", attributes={"group": "one", "unit": "rate"})
    return dict(comparisons=["bone", "tendon"], documents=[doc, {**doc, "url": "https://example.org/2"}],
                rows=[row, {**row, "source": "https://example.org/2"},
                      {**row, "comparison": "pooled"}, {**row, "comparison": "tendon", "verified": False}])


def approved(root):
    proposal = wf.propose(root)
    key = proposal["digest"]
    wf.approve(root, key, "B", "Checked scope, method and permissions.")
    return key


def cli(root, *argv):
    args = build_parser().parse_args(["workflow", *argv, "--project-dir", str(root)])
    return args.handler(args)


def test_cli_scaffold_isolated(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for name in ["alpha", "beta"]:
        root = tmp_path / name
        request = tmp_path / (name + ".json")
        request.write_text(json.dumps({"question": name, "constraints": [], "context": name}))
        assert cli(root, "init", "--request", str(request), "--author", "A") == 0
        assert request_for_planning(root).question == name
        assert not (root / "plans").exists()
    with pytest.raises(ValueError):
        inside(root, "../alpha/research.json")
    with pytest.raises(ValueError):
        inside(root, str(request))
    project(root, references=["missing.md"])
    with pytest.raises(FileNotFoundError):
        wf.propose(root)
    project(root, allow=["network"])
    with pytest.raises(ValueError, match="Restricted"):
        load(root)


@pytest.mark.parametrize("name", methods.CHECKS)
def test_methods(name):
    assert methods.advisory(name).procedure
    payload = dict(request={"question": "q", "context": "", "constraints": []}, goal="g",
                   available_methods=[], literature=None, assignment={"role": name, "rationale": "why", "task": "t"})
    actor, packet = methods.consult(name, payload, lambda *x: x)
    assert actor == "project_specialist" and packet["profile"]["verification"]
    payload["assignment"]["role"] = "other"
    with pytest.raises(ValueError):
        methods.consult(name, payload, lambda *x: x)


def test_method_validation():
    method = methods.advisory("policy_replay")
    for invalid in ([method, method], [replace(method, requires=(method.key,))],
                    [replace(method, requires=("nope@1",))], [replace(method, owner="policy_replay")]):
        with pytest.raises(ValueError):
            methods.registry(invalid)
    assert "custom@2" in methods.registry([replace(method, name="custom", version=2)])


@pytest.mark.parametrize("change", [
    {"allow": []}, {"budget": 0}, {"required_skills": ["missing@1"]},
    {"question": "Simulate or replicate?"}, {"stages": [{"mode": "evidence", "source": "corpus.json",
                                                         "after": ["evidence"]}]},
    {"stages": [{"mode": "observational", "source": "corpus.json"}]},
    {"stages": [{"mode": "evidence", "source": "corpus.json"}]*2},
    {"stages": [{"mode": "evidence", "source": "corpus.json", "skill_version": 2}]},
])
def test_preflight_blocks(tmp_path, change):
    project(tmp_path, **change)
    with pytest.raises(ValueError):
        wf.propose(tmp_path)
    assert not (tmp_path / "runs").exists()


def test_approvals_and_redaction(tmp_path):
    project(tmp_path)
    proposal = wf.propose(tmp_path)
    assert "Synthetic cohort results" not in json.dumps(proposal)
    key = proposal["digest"]
    with pytest.raises(ValueError, match="approval"):
        wf.run(tmp_path, key)
    with pytest.raises(ValueError, match="Independent"):
        wf.approve(tmp_path, key, "a", "ok")
    wf.approve(tmp_path, key, "B", "Checked inputs")
    put(tmp_path, "corpus.json", {**corpus(), "rows": []})
    with pytest.raises(ValueError, match="changed"):
        wf.run(tmp_path, key)


def test_gates_and_review(tmp_path):
    project(tmp_path, stages=[dict(mode="evidence", source="corpus.json"),
                              dict(mode="replication", source="ref.json", after=["evidence"],
                                   requires_direct="bone")], budget=2)
    put(tmp_path, "ref.json", dict(observations=[1, 2, 3], target=2, tolerance=0))
    key = approved(tmp_path)
    folder = wf.directory(tmp_path, key)
    assert wf.run(tmp_path, key, 1)["status"] == "paused"
    original = (folder / "evidence.json").stat().st_mtime_ns
    result = wf.run(tmp_path, key)
    assert original == (folder / "evidence.json").stat().st_mtime_ns
    assert result["status"] == "awaiting_review"
    evidence = json.loads((folder / "evidence.json").read_bytes())["decisions"]
    assert evidence["bone"]["direct_cohorts"] == 1 and len(evidence["bone"]["evidence"]) == 2
    assert evidence["tendon"]["status"] == "insufficient_evidence"
    assert json.loads((folder / "replication.json").read_bytes())["status"] == "match"
    with pytest.raises(ValueError, match="Independent"):
        wf.review(tmp_path, key, "A", "accept", "ok", result["evidence_digest"])
    for verdict in ("revise", "reject"):
        output = wf.review(tmp_path, key, "B", verdict, "Check the comparator", result["evidence_digest"])
    report = Path(output["report"]).read_text(encoding="utf8")
    assert "revise" in report and "reject" in report and "../evidence.json" in report
    put(folder, "evidence.json", {})
    with pytest.raises(ValueError, match="artifact"):
        wf.run(tmp_path, key)


def test_no_evidence(tmp_path):
    project(tmp_path, budget=2, stages=[dict(mode="evidence", source="corpus.json"),
                                      dict(mode="replication", source="ref.json", after=["evidence"],
                                           requires_direct="bone")])
    put(tmp_path, "ref.json", dict(observations=[1], target=2, tolerance=0))
    put(tmp_path, "corpus.json", dict(comparisons=["bone"], documents=[], rows=[]))
    key = approved(tmp_path)
    assert wf.run(tmp_path, key)["status"] == "blocked"
    assert not (tmp_path / "runs/_campaigns").exists()


def test_local_learning(tmp_path):
    def example(i, group, unit, eligible):
        return dict(attributes=dict(id=str(i), group=group, unit=unit), eligible=eligible)
    cases = dict(purpose="Only separately reported rates", fields=["group", "unit"],
                 training=[example(1, "one", "rate", True), example(2, "one", "count", False)],
                 validation=[example(3, "one", "rate", True), example(4, "many", "rate", False)])
    put(tmp_path, "examples.json", cases)
    options = dict(examples="examples.json", stages=[dict(mode="evidence", source="corpus.json",
                                                          comparison_filter="bone")])
    project(tmp_path, skill_rounds=1, **options)
    failed = wf.propose(tmp_path)
    assert failed["status"] == "blocked" and not list(wf._library(tmp_path))
    project(tmp_path, skill_rounds=2, **options)
    key = approved(tmp_path)
    assert wf.run(tmp_path, key)["status"] == "awaiting_review"
    assert len(list(wf._library(tmp_path))) == 1
    assert wf.propose(tmp_path)["plan"]["learning"]["attempts"] == [{"status": "reused"}]
    cases["validation"][0]["eligible"] = False
    cases["validation"][1]["eligible"] = True
    put(tmp_path, "examples.json", cases)
    assert wf.propose(tmp_path)["status"] == "blocked"


def test_paired_rates(tmp_path):
    rows = [dict(unit=i, comparison="delay", period=p, events=n, exposure=2)
            for i, p, n in [("1", "before", 1), ("1", "before", 1), ("1", "after", 3),
                            ("2", "before", 1), ("2", "after", 1), ("3", "before", None)]]
    data = dict(before="A", after="B", exposure_unit="hour", rows=rows,
                comparisons=["delay", "no data"], confounders=["season"])
    project(tmp_path, "Analyze paired rates", inputs={"observational": "trips.json"})
    put(tmp_path, "trips.json", data)
    key = approved(tmp_path)
    result = wf.run(tmp_path, key)
    assert result["status"] == "awaiting_review"
    observed = json.loads((wf.directory(tmp_path, key) / "observational.json").read_bytes())["decisions"]
    assert observed["delay"]["difference"] == .5 and observed["delay"]["pairs"] == 2
    assert observed["delay"]["excluded_units"] == 1
    assert observed["delay"]["totals"]["before"]["exposure"] == 6
    assert observed["delay"]["ci95"] == pytest.approx([-5.85310237, 6.85310237])
    assert observed["no data"]["status"] == "insufficient_evidence"
    with pytest.raises(ValueError):
        science.Panel.model_validate({**data, "after": "A"})


def test_simulation(tmp_path):
    project(tmp_path, "Simulate power", inputs={"simulation": "grid.json"})
    put(tmp_path, "grid.json", dict(effects=[0, .5], seed=42, sample_size=100, replicates=10000, precision=.005))
    key = approved(tmp_path)
    folder = wf.directory(tmp_path, key)
    wf.run(tmp_path, key)
    result = json.loads((folder / "simulation.json").read_bytes())
    a, b = result["scenarios"]
    assert .035 < a["power"] < .065 and b["power"] > .99
    assert a["replicates"] == 10000 and a["stop"] == "precision" and a["failed"] == 0
    data = science.Scenarios.model_validate_json((tmp_path / "grid.json").read_bytes())
    assert science.simulate(data, folder / "batches") == result


def test_replication(tmp_path):
    for values, status in (([0, 2], "match"), ([0, 3], "discrepancy"), (None, "blocked")):
        assert science.replicate(science.Reference(observations=values, target=1, tolerance=.01),
                                 tmp_path)["status"] == status


@pytest.mark.parametrize("fixed", [True, False])
def test_campaign_adapter(tmp_path, monkeypatch, fixed):
    path, root = sample_campaign(tmp_path, monkeypatch, fixed)
    monkeypatch.setattr(tools.tracking, "project_tracking", lambda *_: None)
    project(root, "Benchmark" if fixed else "Optimize", allow=["campaign", "tracking"], budget=2,
            inputs={("fixed" if fixed else "adaptive"): path.relative_to(root).as_posix()})
    assert wf.run(root, approved(root))["status"] == "awaiting_review"
    for op in ("remote", "network", "model"):
        with pytest.raises(ValueError, match="Permission"):
            tools.require(load(root), [op])


def test_cli_end_to_end(tmp_path, capsys):
    project(tmp_path)

    def call(*args):
        assert cli(tmp_path, *args) == 0
        return json.loads(capsys.readouterr().out)

    proposal = call("plan")
    key = proposal["digest"]
    approval = ["--digest", key, "--reviewer", "B", "--note", "Checked verified extractions"]
    call("approve", *approval)
    result = call("run", "--digest", key)
    final = call("review", *approval, "--verdict", "accept", "--evidence-digest", result["evidence_digest"])
    assert "Table 2" in Path(final["report"]).read_text(encoding="utf-8")
    folder = wf.directory(tmp_path, key)
    audit = (folder / "operations.jsonl").read_text()
    assert "screen" in audit and "cohort" not in audit
    with pytest.raises(ValueError):
        call("review", *approval, "--verdict", "accept", "--evidence-digest", "stale")


def test_bind_advisory_steps(tmp_path):
    project(tmp_path, plan="reviewed.json")
    route = dict(steps=[dict(priority="essential", task="Review published studies", capability="Evidence mapping",
                             rationale="Need independent sources", prerequisites=[])])
    saved = dict(request={"question": "Which evidence applies?"}, status="ready", execution_authorized=False,
                 route=route, checks=[dict(outcome="covered")], criteria=["Cite every row"])
    put(tmp_path, "reviewed.json", saved)
    assert wf.propose(tmp_path)["plan"]["steps"][0]["stage"]["route_steps"] == [1]
    project(tmp_path, plan="reviewed.json", stages=[dict(mode="evidence", source="corpus.json")])
    with pytest.raises(ValueError, match="essential"):
        wf.propose(tmp_path)


def test_cannot_approve_locked_change(tmp_path):
    project(tmp_path, protocol="confirmatory", references=["protocol.md"])
    protocol = tmp_path / "protocol.md"
    protocol.write_text("Original")
    key = approved(tmp_path)
    protocol.write_text("Revised")
    with pytest.raises(ValueError, match="changed"):
        wf.run(tmp_path, key)
    amended = wf.propose(tmp_path)["digest"]
    assert amended != key
    with pytest.raises(ValueError, match="approval"):
        wf.run(tmp_path, amended)


def test_external_operations_never_dispatched(tmp_path, monkeypatch):
    project(tmp_path)
    monkeypatch.setattr(tools, "measure", lambda *_: pytest.fail("Unexpected campaign"))
    for op in ("remote", "model", "network", "shell"):
        with pytest.raises(ValueError, match="Permission"):
            tools.dispatch(tmp_path, load(tmp_path), {"operations": [op]}, None, None)


def test_unavailable_and_cross_project(tmp_path, monkeypatch):
    project(tmp_path, allow=["model", "network"], restricted=False)
    monkeypatch.setattr(tools.shutil, "which", lambda _: None)
    with pytest.raises(ValueError, match="Missing"):
        tools.require(load(tmp_path), ["model"])
    other = tmp_path / "unrelated"
    other.mkdir()
    project(other)
    assert not list(wf._library(other))
    assert not (other / "runs").exists()


def test_published_example(tmp_path):
    import shutil
    source = Path(__file__).resolve().parents[1] / "studies/transit-example"
    for file in source.glob("*.json"):
        shutil.copyfile(file, tmp_path / file.name)
    plan = wf.propose(tmp_path)
    assert "Requires direct evidence for weekday" in Path(plan["summary"]).read_text(encoding="utf8")
    key = approved(tmp_path)
    done = wf.run(tmp_path, key)
    report = wf.review(tmp_path, key, "Verifier", "accept", "Synthetic case verified.", done["evidence_digest"])
    text = Path(report["report"]).read_text(encoding="utf8")
    assert "Recomputed 10" in text and "weekend · insufficient_evidence" in text


def test_interrupted_batches_skip_used_seeds(tmp_path, monkeypatch):
    data = science.Scenarios(effects=[0.1], sample_size=10, seed=7, replicates=2400, precision=.001)
    generate = science.np.random.default_rng
    seen = []

    def interrupt(seed):
        if seed[-1] == 1000 and len(seen) == 1:
            seen.append(None)
            raise RuntimeError("interrupted")
        seen.append(seed[-1])
        return generate(seed)

    monkeypatch.setattr(science.np.random, "default_rng", interrupt)
    with pytest.raises(RuntimeError, match="interrupted"):
        science.simulate(data, tmp_path)
    assert science.simulate(data, tmp_path)["scenarios"][0]["replicates"] == 2400
    assert seen == [0, None, 1000, 2000]

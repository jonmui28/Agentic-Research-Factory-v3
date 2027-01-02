"""Run from the checkout with python tests/workflow_benchmark.py. Synthetic inputs only."""
import contextlib
import io
import json
import statistics
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = "12de6a75edfb5e08ac90d04de20bfaefa76117a4"
CASES = {
    "fixed": "Run a fixed materials benchmark",
    "adaptive": "Optimize materials yield",
    "evidence": "Review published studies of injury rates",
    "observational": "Estimate paired injury rates",
    "simulation": "Simulate a power curve",
    "replication": "Recompute average transit delay",
    "transfer": "Review evidence of weekday transit delays",
}


def arrange(root, case, rounds, monkeypatch):
    from test_workflow_compat import sample_campaign
    from research_factory import tracking

    def put(name, payload):
        (root / name).write_text(json.dumps(payload), encoding="utf-8")

    mode = "evidence" if case == "transfer" else case
    spec = dict(schema_version=1, revision="1", question=CASES[case], author="designer",
                goal=CASES[case], allow=["screen", "statistics"], inputs={mode: "input.json"},
                skill_rounds=rounds)
    if case in ("fixed", "adaptive"):
        path, root = sample_campaign(root, monkeypatch, case == "fixed")
        monkeypatch.setattr(tracking, "project_tracking", lambda *_: None)
        spec.update(allow=["campaign", "tracking"], budget=2,
                    stages=[dict(mode=case, source=path.relative_to(root).as_posix(), cost=2)])
    elif mode == "evidence":
        doc = dict(title="Synthetic study", text="Synthetic results", url="https://example.org/1")
        row = dict(source=doc["url"], locator="Table 2", cohort="unit", comparison="rate",
                   population="sample", window="week", denominator=100, estimate=.2, direct=True,
                   verified=True, reason="Separate result", attributes={"day": "workday"})
        rows = [row, dict(row)]
        if case == "transfer":
            rows.append({**row, "cohort": "exclude", "attributes": {"day": "weekend"}})
            spec.update(examples="labels.json", stages=[dict(mode=mode, source="input.json",
                                                             comparison_filter="rate")])
            def pair(group):
                return [dict(attributes=dict(day=day, group=group), eligible=day == "workday")
                        for day in ("workday", "weekend")]
            put("labels.json", dict(purpose="Weekdays only", fields=["day"],
                                    training=pair("a"), validation=pair("b")))
        put("input.json", dict(documents=[doc], comparisons=["rate", "unreported"], rows=rows))
    elif case == "observational":
        rows = [dict(unit=i, comparison="rate", period=p, events=1, exposure=2)
                for i in ("1", "2", "3") for p in ("before", "after")]
        put("input.json", dict(before="early", after="late", exposure_unit="hour", comparisons=["rate"],
                               confounders=["season"], rows=rows))
    elif case == "simulation":
        put("input.json", dict(effects=[0, .5], sample_size=100, seed=42, replicates=10000, precision=.005))
    else:
        put("input.json", dict(target=10, tolerance=.01, observations=[8, 12]))
    put("research.json", spec)
    return root, mode


def check(mode, result):
    if mode in ("fixed", "adaptive"):
        return result["completed_steps"] == 2 and result["status"] == "complete"
    if mode == "observational":
        return result["decisions"]["rate"]["difference"] == 0
    if mode == "replication":
        return result["status"] == "match" and result["recomputed"] == 10
    if mode == "simulation":
        a, b = result["scenarios"]
        return .035 < a["power"] < .065 and b["power"] > .99
    decisions = result["decisions"]
    return decisions["rate"]["direct_cohorts"] == 1 and decisions["unreported"]["status"] == "insufficient_evidence"


def trial(case, version, tmp, mp):
    from research_factory import generic_campaign
    root, mode = arrange(tmp, case, 2 if version == "learning" else 0, mp)
    if version == "baseline":
        from research_factory.cli import build_parser
        assert "workflow" not in build_parser()._subparsers._group_actions[0].choices
        if mode in ("fixed", "adaptive"):
            result = generic_campaign.run_campaign(root / "campaigns/charter.json", root, 2)
            assert check(mode, result)
            return "verified"
        return "no adapter"
    from research_factory import workflow
    plan = workflow.propose(root)
    assert plan["plan"]["cost"] <= 2
    assert [step["stage"]["mode"] for step in plan["plan"]["steps"]] == [mode]
    if plan["status"] == "blocked":
        assert case == "transfer" and version == "disabled"
        return "blocked"
    key = plan["digest"]
    workflow.approve(root, key, "fixture-reviewer", "Synthetic protocol only.")
    result = workflow.run(root, key)
    folder = workflow.directory(root, key)
    assert check(mode, json.loads((folder / (mode + ".json")).read_bytes()))
    workflow.review(root, key, "fixture-reviewer", "accept", "Reference check passed.", result["evidence_digest"])
    assert workflow.run(root, key) == result
    return "verified"


def worker(checkout, version):
    sys.path[:0] = [str(checkout / "src"), str(checkout)]
    import agents
    sys.modules["research_factory_roles"] = agents
    for case in CASES:
        times = []
        states = []
        for _ in range(2):
            with tempfile.TemporaryDirectory() as temp, pytest.MonkeyPatch.context() as mp:
                with contextlib.redirect_stdout(io.StringIO()):
                    start = time.perf_counter()
                    states.append(trial(case, version, Path(temp), mp))
                    times.append(time.perf_counter()-start)
        assert states[0] == states[1]
        print(f"| {case} | {version} | {states[0]} | {statistics.mean(times):.3f} | {abs(times[1]-times[0]):.3f} |",
              flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 3:
        worker(Path(sys.argv[1]), sys.argv[2])
    else:
        with tempfile.TemporaryDirectory() as temp:
            archive = subprocess.check_output(["git", "archive", "--format=zip", BASE, "src", "agents"], cwd=ROOT)
            with zipfile.ZipFile(io.BytesIO(archive)) as bundle:
                bundle.extractall(temp)
            for label in ("baseline", "disabled", "learning"):
                subprocess.run([sys.executable, __file__, temp if label == "baseline" else str(ROOT), label], check=True)

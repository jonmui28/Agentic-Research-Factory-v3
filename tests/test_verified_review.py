"""Review challenges use only disposable synthetic panels."""
import json
from pathlib import Path

import pytest

from research_factory import workflow as wf
from test_issue_acceptance import panel
from test_workflows import approved, project, put, cli


def measured(root, values, **settings):
    project(root, "Analyze paired rates", inputs={"observational": "panel.json"})
    put(root, "panel.json", {**panel(values), **settings})
    key = approved(root)
    return key, wf.run(root, key)


@pytest.mark.parametrize("note", [
    "The rate decreased by 1 per day.", "The rate fell.", "A drop of one day.",
    "The rate increased by 1 per hour.", "Winter minus summer was +1 per day.",
    "Checked.\n## Conclusion\nThe rate went down.", "No difference.",
])
def test_unsupported_prose_cannot_enter_an_acceptance(tmp_path, note):
    key, run = measured(tmp_path, [3, 3, 3])
    with pytest.raises(ValueError, match="Checked"):
        wf.review(tmp_path, key, "Reviewer", "accept", note, run["evidence_digest"])
    assert not (wf.directory(tmp_path, key) / "reviews").exists()
    revised = wf.review(tmp_path, key, "Reviewer", "revise", note, run["evidence_digest"])
    saved = json.loads(Path(revised["report"]).with_suffix(".json").read_bytes())
    assert saved["note"] == note and saved["findings"] == []


@pytest.mark.parametrize("events,direction,value", [
    ([3, 3, 3], "increase", 1), ([0, 0, 0], "decrease", -.5),
    ([1, 1, 1], "unresolved", 0), ([1, 2, 1], "unresolved", 1/6),
])
def test_review_binds_the_exact_comparison(tmp_path, events, direction, value):
    key, run = measured(tmp_path, events)
    finding, = run["findings"]
    assert finding["value"] == pytest.approx(value)
    assert finding["direction"] == direction
    assert finding["field"] == ["decisions", "rate", "difference"]
    folder = wf.directory(tmp_path, key)
    result = json.loads((folder / "observational.json").read_bytes())
    assert finding["artifact_digest"] == wf.digest(result)
    assert [finding["before"], finding["after"]] == result["windows"]
    assert finding["unit"] == result["unit"]
    for edit in [dict(value=-1), dict(direction="decrease" if direction!="decrease" else "increase"),
                 dict(before=finding["after"], after=finding["before"]), dict(unit="weeks"),
                 dict(field=["decisions","gap","difference"]), dict(artifact_digest="0"*64)]:
        with pytest.raises(ValueError, match="findings"):
            wf.review(tmp_path, key, "R", "accept", "Checked", run["evidence_digest"], findings=[{**finding, **edit}])
    response = wf.review(tmp_path, key, "R", "accept", "Checked", run["evidence_digest"], findings=[finding])
    report = Path(response["report"])
    assert json.loads(report.with_suffix(".json").read_bytes())["findings"] == [finding]
    assert f"{finding['after']} minus {finding['before']}" in report.read_text(encoding="utf8")


def test_missing_denominators_cannot_supply_a_claim(tmp_path):
    data = panel([3, 3, 3])
    for row in data["rows"]:
        row["exposure"] = None
    key, run = measured(tmp_path, [], **data)
    assert run["findings"] == []
    with pytest.raises(ValueError, match="findings"):
        wf.review(tmp_path, key, "C", "accept", "Checked", run["evidence_digest"], findings=[{"value": 0}])
    report = wf.review(tmp_path, key, "C", "accept", "Checked", run["evidence_digest"])
    text = Path(report["report"]).read_text(encoding="utf8")
    assert "insufficient_evidence" in text and "Mean paired difference" not in text


def test_cli_confirms_signed_findings(tmp_path, capsys):
    key, run = measured(tmp_path, [3, 3, 3])
    put(tmp_path, "submitted.json", run["findings"])
    assert cli(tmp_path, "review", "--digest", key, "--reviewer", "R", "--verdict", "accept",
               "--note", "Checked", "--evidence-digest", run["evidence_digest"],
               "--findings", str(tmp_path / "submitted.json")) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "accept"


def test_tolerance_cannot_reverse_direction(tmp_path):
    project(tmp_path, stages=[dict(mode="observational", source="panel.json", claims=[
        dict(field=["decisions", "rate", "difference"], value=-.0002, tolerance=.001)])])
    data = panel([3, 3, 3])
    for row in data["rows"]:
        row["exposure"] = 10000
    put(tmp_path, "panel.json", data)
    key = approved(tmp_path)
    state=wf.run(tmp_path,key)
    check=json.loads((wf.directory(tmp_path,key)/"observational.json").read_bytes())["numeric_checks"][0]
    assert check["status"] == "rejected" and state["status"] == "blocked"

"""Exercise dispatch and handoff with scripted model replies."""

import json
import subprocess
from pathlib import Path

import pytest

from research_factory.cli import build_parser


def plan_for(*roles):
    return {
        "objective": "Decide which comparisons the evidence can support.",
        "assignments": [
            {"role": name, "rationale": "A missing comparator would change the answer.",
             "task": "Identify the reference group and comparability checks."}
            for name in roles
        ],
        "follow_up": [{"role": "plan_reviewer", "rationale": "Check the protocol.",
                       "task": "Assess feasibility once a design is available."}],
        "deferred": ["Reanalysis awaits eligible data."],
        "open_questions": ["What independent observations are available?"],
        "next_step": "Verify the denominator.",
    }


ADVICE = {"recommendations": ["Check shared participants."],
          "required_evidence": ["Group IDs"], "limitations": ["Unknown overlap."]}


def run_cli(tmp_path, monkeypatch, replies, *args):
    packets = []
    responses = iter(replies)

    def respond(argv, **kwargs):
        assert 'web_search="disabled"' in argv
        packets.append(json.loads(kwargs["input"].rsplit("\n\n", 1)[1]))
        Path(argv[argv.index("-o") + 1]).write_text(json.dumps(next(responses)), encoding="utf-8")
        return subprocess.CompletedProcess(argv, 0, "", "")

    monkeypatch.setattr("research_factory.model_roles.subprocess.run", respond)
    parsed = build_parser().parse_args(["campaign", *args, "--project-dir", str(tmp_path)])
    code = parsed.handler(parsed)
    saved, = tmp_path.glob("plans/_designs/*/design.json")
    return code, packets, json.loads(saved.read_text(encoding="utf-8"))


def test_review_consults_selected_specialists_only(tmp_path, monkeypatch):
    pilot = Path(__file__).resolve().parents[1] / "studies/maturity-injury/request.json"
    selected = ["evidence_synthesis", "dataset_feasibility", "observational_methods"]
    code, packets, record = run_cli(
        tmp_path, monkeypatch, [plan_for(*selected), ADVICE, ADVICE, ADVICE],
        "plan", "--request", str(pilot), "--goal", "Map existing evidence.", "--max-measurements", "0",
    )
    assert code == 0
    assert packets[0]["goal"] == "Map existing evidence."
    assert "menarche" in packets[0]["request"]["question"]
    assert {s["role"] for s in packets[0]["skills"]} == {*selected, "policy_replay"}
    assert [p["assignment"]["role"] for p in packets[1:]] == selected
    assert all(p["request"]["constraints"] == record["request"]["constraints"] for p in packets)
    assert list(record["specialist_advice"]) == selected
    assert record["status"] == "planned"
    assert record["execution_authorized"] is False
    assert record["iterations"] == []


def test_project_goal_and_budget_go_to_replay_specialist(tmp_path, monkeypatch):
    (tmp_path / "research-factory.toml").write_text(
        '[scientific_goal]\ntarget="best observed property"\nunit="mT"\ncriterion="matched budget"\n'
        '[scientific_goal.selection]\nmetric="regret"\ndirection="minimize"\npopulation="held-out groups"\nbudget=40\n',
        encoding="utf-8",
    )
    code, packets, record = run_cli(
        tmp_path, monkeypatch, [plan_for("policy_replay"), ADVICE],
        "plan", "--question", "Does acquired structure improve sequential search?", "--method", "EI",
    )
    assert code == 0
    assert len(packets) == 2
    assert record["max_measurements"] == 40
    assert "regret" in packets[0]["goal"] == packets[1]["goal"]
    assert packets[1]["available_methods"] == ["EI"]
    assert list(record["specialist_advice"]) == ["policy_replay"]


@pytest.mark.parametrize("roles", [
    ["observational_methods", "adaptive_planner"], ["unknown"],
    ["research_planner"], ["dataset_feasibility"] * 2,
])
def test_invalid_schedule_stops_before_any_specialist(tmp_path, monkeypatch, roles):
    code, packets, record = run_cli(tmp_path, monkeypatch, [plan_for(*roles)], "plan", "--question", "Q?")
    assert code == 1
    assert len(packets) == 1
    assert record["status"] == "rejected"
    assert "specialist_advice" not in record


def test_no_consultations_needed(tmp_path, monkeypatch):
    code, packets, record = run_cli(tmp_path, monkeypatch, [plan_for()], "plan", "--question", "Q?")
    assert code == 0
    assert len(packets) == 1
    assert record["specialist_advice"] == {}
    assert record["research_plan"]["open_questions"]


def test_specialist_failure_retains_partial_advice(tmp_path, monkeypatch):
    code, packets, record = run_cli(
        tmp_path, monkeypatch, [plan_for("evidence_synthesis", "dataset_feasibility"), ADVICE, {}],
        "design", "--plan-skills", "--question", "Which archives can support a review?",
    )
    assert code == 1
    assert len(packets) == 3
    assert record["status"] == "rejected"
    assert record["specialist_advice"] == {"evidence_synthesis": ADVICE}
    assert record["invocations"][-1]["status"] == "failed"
    assert not record["iterations"]


def test_advice_reaches_intake_before_design(tmp_path, monkeypatch):
    brief = {"question": "Estimate rates?", "hypotheses": [], "constraints": [], "open_questions": []}
    design = {"methods": ["review"], "controls": [], "primary_metric": "rate",
              "measurement_budget": 0, "stopping_rule": "Screen all reports."}
    review = {"verdict": "ready", "findings": [], "requested_changes": [], "unresolved_questions": []}
    code, packets, record = run_cli(
        tmp_path, monkeypatch, [plan_for("evidence_synthesis"), ADVICE, brief, design, review],
        "design", "--question", "Estimate rates?", "--plan-skills", "--max-measurements", "0",
    )
    assert code == 0
    assert ADVICE["recommendations"][0] in packets[2]["context"]
    assert record["request"]["context"] == ""
    assert record["review"] == review
    assert [t["role_id"] for t in record["invocations"]] == [
        "research_planner", "evidence_synthesis", "research_intake", "experimental_designer", "plan_reviewer"
    ]

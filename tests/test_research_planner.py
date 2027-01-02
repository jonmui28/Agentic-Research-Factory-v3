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

PROFILE = {"role": "local_time_alignment", "capability": "Split exposure at dated landmarks",
           "procedure": ["Align exposure intervals and landmark dates."],
           "verification": "The interval-specific hours must sum to the original total."}


ROUTE = {"steps": [
    {"task": "Allocate exposure.", "priority": "essential", "rationale": "Rates need comparable hours.",
     "capability": "Split intervals.", "prerequisites": []},
    {"task": "Inspect sensitivity.", "priority": "helpful", "rationale": "Check date uncertainty.",
     "capability": "Shift dates.", "prerequisites": [1]},
]}


def team(*roles, additions=None):
    return {"criteria": ["Map the comparison to documented time at risk."],
            "plan": plan_for(*roles), "additions": additions or []}


def audit(outcome, owner="observational_methods"):
    return {"checks": [{"criterion": 1, "outcome": outcome, "basis": "Check the timed denominator.",
                        "action": "Verify conservation of exposure after splitting."}],
            "work_packages": [{"owner": owner, "steps": [1], "inputs": ["Sessions"], "procedure": "Allocate hours.",
                               "deliverable": "Interval register", "acceptance_test": "Hours agree."}]}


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
    previous = set(tmp_path.glob("plans/_designs/*/design.json"))
    code = parsed.handler(parsed)
    saved, = set(tmp_path.glob("plans/_designs/*/design.json")) - previous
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


def test_limits_and_manual_override(tmp_path, monkeypatch):
    for value in ("-1", "5"):
        with pytest.raises(ValueError, match="skill-rounds"):
            run_cli(tmp_path, monkeypatch, [], "plan", "--question", "Q?", "--skill-rounds", value)
    (tmp_path / "research-factory.toml").write_text("[planning]\nskill_rounds = true\n")
    with pytest.raises(ValueError, match="skill-rounds"):
        run_cli(tmp_path, monkeypatch, [], "plan", "--question", "Q?")
    code, packets, record = run_cli(tmp_path, monkeypatch, [plan_for()], "plan", "--question", "Q?",
                                    "--skill-rounds", "0")
    assert code == 0 and len(packets) == 1
    assert "project" not in record


def test_reviewed_project_reaches_designer_intake(tmp_path, monkeypatch):
    (tmp_path / "research-factory.toml").write_text("[planning]\nskill_rounds = 2\n")
    brief = {"question": "Can we compare?", "hypotheses": [], "constraints": [], "open_questions": []}
    design = {"methods": ["review"], "controls": [], "primary_metric": "rate",
              "measurement_budget": 0, "stopping_rule": "Screen all reports."}
    review = {"verdict": "ready", "findings": [], "requested_changes": [], "unresolved_questions": []}
    code, packets, record = run_cli(tmp_path, monkeypatch, [
        ROUTE, team("observational_methods"), ADVICE, audit("covered"), brief, design, review,
    ], "design", "--question", "Q?", "--max-measurements", "0")
    assert code == 0 and record["project"]["status"] == "ready"
    assert "Interval register" in packets[4]["context"]
    assert "Split intervals." in packets[4]["context"]
    assert "skills" not in packets[0] and "profiles" not in packets[0]
    assert packets[1]["route"] == packets[3]["route"] == record["project"]["route"] == ROUTE
    assert record["review"] == review
    assert not record["execution_authorized"]


def test_conflicting_skill_cannot_replace_existing_entry(tmp_path):
    from research_factory.team_learning import keep_profiles, read_library

    catalog = tmp_path / "plans/_skills/catalog.json"
    name = PROFILE["role"]
    keep_profiles(catalog, {name: PROFILE})
    with pytest.raises(ValueError, match="already uses"):
        keep_profiles(catalog, {name: {**PROFILE, "verification": "Different test."}})
    assert read_library(catalog) == {name: PROFILE}
    assert not catalog.with_suffix(".lock").exists()
    assert read_library(None) == {}


def test_team_closes_gap_then_reuses_profile_in_project_only(tmp_path, monkeypatch):
    (tmp_path / "research-factory.toml").write_text("[planning]\nskill_rounds = 3\n")
    name = PROFILE["role"]
    advice = {**ADVICE, "recommendations": ["Inspect boundary-crossing sessions."]}
    replies = [
        ROUTE, team("observational_methods"), ADVICE, audit("skill_gap"),
        team(name, additions=[PROFILE]), advice, audit("covered", name),
    ]
    code, packets, record = run_cli(tmp_path, monkeypatch, replies, "plan", "--question", "Estimate injury rates?")
    assert code == 0
    assert packets[4]["previous_review"] == replies[3]
    assert packets[4]["consultations"][0]["advice"] == ADVICE
    assert packets[5]["profile"] == PROFILE
    assert packets[6]["profiles"] == [PROFILE]
    assert packets[5]["assignment"]["role"] == name
    assert len(packets[6]["consultations"]) == 2
    assert packets[4]["route"] == packets[1]["route"]
    assert [x["status"] for x in record["team_history"]] == ["revise", "ready"]
    assert [t["iteration"] for t in record["invocations"]] == [1, 1, 1, 1, 2, 2, 2]
    assert record["saved_skills"] == [name]
    assert record["project"]["execution_authorized"] is False
    project, = tmp_path.glob("plans/_designs/*/project.json")
    assert json.loads(project.read_bytes()) == record["project"]
    handoff = project.with_suffix(".md").read_text(encoding="utf-8")
    assert name in handoff and "Interval register" in handoff
    assert "Hours agree." in handoff
    assert "Inspect sensitivity." in handoff and "Deferred" in handoff
    assert record["specialist_advice"] == {"observational_methods": ADVICE, name: advice}

    replies = [ROUTE, team(name), advice, audit("covered", name)]
    # Retain project files and start an independent run.
    code, packets, reused = run_cli(tmp_path, monkeypatch, replies, "plan", "--question", "Repeat on a new sport?")
    assert code == 0
    assert "profiles" not in packets[0]
    assert packets[1]["profiles"] == [PROFILE]
    assert packets[1]["consultations"] == []
    assert packets[2]["profile"] == PROFILE
    assert "saved_skills" not in reused
    assert not (tmp_path / "plans/_skills/catalog.lock").exists()


@pytest.mark.parametrize("outcome,limit,state", [
    ("external_blocker", 3, "blocked"), ("skill_gap", 1, "round_limit"), ("skill_gap", 3, "stalled"),
])
def test_unready_team_stops_design_without_promoting(tmp_path, monkeypatch, outcome, limit, state):
    name = PROFILE["role"]
    replies = [ROUTE, team(name, additions=[PROFILE]), ADVICE, audit(outcome, name), team(name)]
    code, packets, record = run_cli(tmp_path, monkeypatch, replies, "design", "--skill-rounds", str(limit),
                                    "--question", "Are data linkable?")
    assert code == 2
    assert len(packets) == (5 if state == "stalled" else 4)
    assert record["project"]["status"] == state
    assert not record["iterations"]
    assert not (tmp_path / "plans/_skills/catalog.json").exists()


@pytest.mark.parametrize("bad", ["unregistered_role", "../new_agent", "research_planner", "local_../foo"])
def test_new_profile_cannot_change_dispatch(tmp_path, monkeypatch, bad):
    bad_profile = dict(PROFILE, role=bad)
    code, packets, record = run_cli(tmp_path, monkeypatch, [ROUTE, team(bad, additions=[bad_profile])],
                                    "plan", "--skill-rounds", "1", "--question", "Q?")
    assert code == 1
    assert len(packets) == 2
    assert record["status"] == "rejected"


@pytest.mark.parametrize("repeat_error", [False, True])
def test_replan_local_follow_up_once_before_dispatch(tmp_path, monkeypatch, repeat_error):
    from research_factory.team_learning import keep_profiles

    role = PROFILE["role"]
    keep_profiles(tmp_path / "plans/_skills/catalog.json", {role: PROFILE})
    invalid = team("observational_methods")
    invalid["plan"]["follow_up"][0]["role"] = role
    replies = [ROUTE, invalid, invalid if repeat_error else team(role), ADVICE, audit("covered", role)]
    code, packets, record = run_cli(tmp_path, monkeypatch, replies, "plan", "--skill-rounds", "1",
                                    "--question", "How should exposure be allocated?")
    assert packets[2]["criteria"] == invalid["criteria"]
    assert "follow_up_roles" in packets[2]["request"]["constraints"][-1]
    assert packets[0]["request"] == record["request"]
    assert not record["execution_authorized"]
    if repeat_error:
        assert code == 1 and record["status"] == "rejected"
        assert len(packets) == 3
    else:
        assert code == 0 and record["project"]["status"] == "ready"
        assert packets[3]["profile"] == PROFILE
        assert packets[3]["request"] == record["request"]
        assert len(record["team_history"]) == 1


def test_cannot_drop_a_failed_criterion(tmp_path, monkeypatch):
    reply = team("observational_methods")
    changed = {**reply, "criteria": ["Just count reports."]}
    code, packets, record = run_cli(tmp_path, monkeypatch, [ROUTE, reply, ADVICE, audit("skill_gap"), changed],
                                    "plan", "--skill-rounds", "2", "--question", "Q?")
    assert code == 1
    assert "criteria" in record["error"]
    assert len(packets) == 5


def test_cannot_defer_an_essential_step_even_if_other_steps_are_covered(tmp_path, monkeypatch):
    second = dict(ROUTE["steps"][1], priority="essential")
    route = {"steps": [ROUTE["steps"][0], second]}
    code, _, record = run_cli(tmp_path, monkeypatch, [
        route, team(PROFILE["role"], additions=[PROFILE]), ADVICE, audit("covered", PROFILE["role"]),
    ], "design", "--skill-rounds", "1", "--question", "Can the interval be reconstructed?")
    assert code == 1 and "essential step 2" in record["error"]
    assert not record["iterations"]
    assert not (tmp_path / "plans/_skills/catalog.json").exists()


@pytest.mark.parametrize("parents", [[2], [1, 1], [0]])
def test_route_rejects_forward_or_duplicate_dependencies(tmp_path, monkeypatch, parents):
    route = {"steps": [ROUTE["steps"][0], dict(ROUTE["steps"][1], prerequisites=parents)]}
    code, packets, record = run_cli(tmp_path, monkeypatch, [route], "plan", "--skill-rounds", "1",
                                    "--question", "Which studies can answer this?")
    assert code == 1 and record["status"] == "rejected"
    assert len(packets) == 1


@pytest.mark.parametrize("bad", ["owner", "criterion", "essential", "unknown", "order"])
def test_invented_owners_and_incomplete_review_rejected(tmp_path, monkeypatch, bad):
    review = audit("covered")
    if bad == "owner":
        review["work_packages"][0]["owner"] = "invented"
    elif bad == "criterion":
        review["checks"][0]["criterion"] = 2
    else:
        review["work_packages"][0]["steps"] = {"essential": [2], "unknown": [3], "order": [2, 1]}[bad]
    code, _, record = run_cli(tmp_path, monkeypatch, [ROUTE, team("observational_methods"), ADVICE, review],
                              "plan", "--skill-rounds", "1", "--question", "Q?")
    assert code == 1
    assert record["status"] == "rejected"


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
        "research_planner", "project_specialist", "research_intake", "experimental_designer", "plan_reviewer"
    ]
    assert record["invocations"][1]["skill_id"] == "evidence_synthesis"

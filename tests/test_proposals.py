"""Proposal workflow regression tests with no live model or measurements."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from research_factory.cli import build_parser
from research_factory.model_roles import invoke_role, load_role
from research_factory.proposals import (
    _check_analysis_review, _digest, final_experiment_constraints, propose, read_replay,
)
from research_factory.role_contracts import ProposalResponse, ROLE_CONTRACTS


FIXTURE = Path(__file__).resolve().parents[1] / "docs/examples/missing-pair-evidence.json"
ANALYSIS = {
    "evidence_sufficiency": "incomplete",
    "findings": [{"claim": "One paired seed is missing the DE arm.", "claim_type": "observation",
                  "evidence_ids": ["pair-23-incomplete"]}],
    "uncertainties": ["The paired difference for seed 23 is unknown."],
    "competing_explanations": ["Seed sensitivity", "A consistent method effect"],
}
ANALYSIS_ACCEPT = {"verdict": "accept", "issues": [], "requested_changes": [], "unresolved_questions": []}
DECISION = {
    "action": "propose", "candidate_id": "complete-pair-23", "question": None,
    "method_proposal": None,
    "rationale": "Complete the pair before interpreting a method effect.",
    "evidence_ids": ["pair-23-incomplete"],
    "expected_outcomes": ["A lower DE objective supports improvement for seed 23.",
                          "A higher DE objective supports seed sensitivity."],
}


def role_response(decision):
    action = decision["action"]
    wire = {key: decision[key] for key in ("action", "rationale", "evidence_ids")}
    if action == "propose":
        key = "method_proposal" if decision.get("method_proposal") is not None else "candidate_id"
        wire.update(target={key: decision[key]}, expected_outcomes=decision["expected_outcomes"])
    elif action == "ask":
        wire["question"] = decision["question"]
    return {"decision": wire}


class ProposalTests(unittest.TestCase):
    def test_cli_uses_role_settings_and_saves_advisory_proposal(self):
        for role_id in ROLE_CONTRACTS:
            self.assertEqual(load_role(role_id).metadata.id, role_id)
        report_analysis = dict(
            ANALYSIS,
            condition_checks=[dict(condition="Both paired arms", status="unmeasured",
                                   evidence="Missing DE arm", evidence_ids=["pair-23-incomplete"])],
            fit_decision=None,
            scientific_conclusion=dict(claim="Method effect unresolved", claim_type="interpretation",
                                       evidence_ids=["pair-23-incomplete"]),
        )
        answers = iter([report_analysis, ANALYSIS_ACCEPT, role_response(DECISION)])
        prompts = []

        def fake_codex(argv, **kwargs):
            prompts.append(kwargs["input"])
            role_id = ("results_analyst", "results_analysis_reviewer", "next_step_proposer")[len(prompts) - 1]
            settings = load_role(role_id).metadata
            self.assertEqual(argv[argv.index("-m") + 1], settings.model)
            self.assertIn(f'model_reasoning_effort="{settings.reasoning_effort}"', argv)
            self.assertEqual(argv[argv.index("--disable") + 1], "shell_tool")
            Path(argv[argv.index("-o") + 1]).write_text(json.dumps(next(answers)), encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with tempfile.TemporaryDirectory() as temp:
            args = build_parser().parse_args(["campaign", "propose", "--evidence", str(FIXTURE),
                                              "--output-dir", temp])
            with patch("research_factory.model_roles.subprocess.run", side_effect=fake_codex) as cli:
                self.assertEqual(args.handler(args), 0)
                self.assertEqual(cli.call_count, 3)
            record_path, = Path(temp).glob("*/proposal.json")
            record = json.loads(record_path.read_text(encoding="utf-8"))
            self.assertEqual(record["status"], "ready_for_review")
            self.assertFalse(record["execution_authorized"])
            self.assertEqual(record["decision"], DECISION)
            self.assertTrue(all(row["role_sha256"] for row in record["invocations"]))
            self.assertIn(ANALYSIS["findings"][0]["claim"], prompts[2])
            analyst_input, reviewer_input, proposer_input = (json.loads(prompt.rsplit("\n\n", 1)[-1]) for prompt in prompts)
            self.assertEqual(analyst_input["snapshot"], reviewer_input["snapshot"])
            self.assertEqual(analyst_input["snapshot"]["actions"], [])
            self.assertEqual(proposer_input["snapshot"], read_replay(FIXTURE).model_dump(mode="json"))
            self.assertEqual(proposer_input["analysis_review"], ANALYSIS_ACCEPT)
            self.assertEqual(record["analysis_review"]["verdict"], "accept")
            self.assertEqual({p.name for p in record_path.parent.iterdir()},
                             {"proposal.json", "evidence.json", "proposal.md"})
            report = record_path.with_suffix(".md").read_text(encoding="utf-8")
            self.assertIn(ANALYSIS["findings"][0]["claim"], report)
            self.assertIn("**unmeasured** Both paired arms", report)
            self.assertIn("### Fit decision", report)
            self.assertIn("### Scientific conclusion", report)
            self.assertIn("Method effect unresolved", prompts[2])
            self.assertIn("## Next-step proposal", report)
            self.assertIn(DECISION["rationale"], report)
            self.assertIn("`pair-23-incomplete`", report)

    def test_stale_unknown_and_out_of_budget_proposals_are_rejected(self):
        snapshot = read_replay(FIXTURE)
        cases = [
            ({"candidate_id": "fabricated"}, snapshot, "not in the snapshot"),
            ({"candidate_id": "higher-budget-pair-24"}, snapshot, "exceeds"),
            ({"evidence_ids": ["fabricated"]}, snapshot, "outside the snapshot"),
            ({}, snapshot.model_copy(update={"remaining_measurements": 0}), "Evidence changed"),
        ]
        for override, second_snapshot, error in cases:
            with self.subTest(error=error), tempfile.TemporaryDirectory() as temp:
                reads = iter([snapshot, second_snapshot])
                with patch("research_factory.proposals.invoke_role",
                           side_effect=[ANALYSIS, ANALYSIS_ACCEPT, role_response({**DECISION, **override})]):
                    path, record = propose(lambda: next(reads), Path(temp))
                self.assertTrue(path.is_file())
                self.assertEqual(record["status"], "rejected")
                self.assertIn(error, record["error"])
                self.assertFalse(record["execution_authorized"])

    def test_ask_and_stop_have_distinct_reviewable_outcomes(self):
        snapshot = read_replay(FIXTURE)
        for action, question in (("ask", "Are the starting designs equivalent?"), ("stop", None)):
            with self.subTest(action=action), tempfile.TemporaryDirectory() as temp:
                decision = {**DECISION, "action": action, "question": question,
                            "candidate_id": None, "expected_outcomes": []}
                with patch("research_factory.proposals.invoke_role",
                           side_effect=[ANALYSIS, ANALYSIS_ACCEPT, role_response(decision)]):
                    _, record = propose(lambda: snapshot, Path(temp))
                self.assertEqual(record["status"], "ready_for_review")
                self.assertEqual(record["decision"]["action"], action)

    def test_ask_contract_excludes_experiment_fields_even_with_open_questions(self):
        snapshot = read_replay(FIXTURE)
        accepted = {**ANALYSIS_ACCEPT, "unresolved_questions": ["Will this replicate on other seeds?"]}
        question = "Which starting design should a follow-up reuse?"
        ask = {
            "action": "ask", "question": question, "rationale": "The follow-up scope needs clarification.",
            "evidence_ids": [],
        }
        for response in (ask, {**ask, "expected_outcomes": ["The experiment may replicate the result."]}):
            with self.subTest(response=response), tempfile.TemporaryDirectory() as temp:
                def fake_codex(argv, **kwargs):
                    schema_path = Path(argv[argv.index("--output-schema") + 1])
                    schema = json.loads(schema_path.read_text(encoding="utf-8"))
                    packet = json.loads(kwargs["input"].rsplit("\n\n", 1)[-1])
                    self.assertEqual(packet["analysis_review"], accepted)
                    self.assertEqual(schema["type"], "object")
                    self.assertFalse(schema["$defs"]["AskAction"]["additionalProperties"])
                    self.assertNotIn("expected_outcomes", schema["$defs"]["AskAction"]["properties"])
                    Path(argv[argv.index("-o") + 1]).write_text(json.dumps({"decision": response}), encoding="utf-8")
                    return subprocess.CompletedProcess(argv, 0, "", "")

                def invoke(role, payload, trace):
                    if role == "results_analyst":
                        return ANALYSIS
                    if role == "results_analysis_reviewer":
                        return accepted
                    return invoke_role(role, payload, trace)

                with patch("research_factory.proposals.invoke_role", side_effect=invoke), patch(
                    "research_factory.model_roles.subprocess.run", side_effect=fake_codex,
                ) as cli:
                    _, record = propose(lambda: snapshot, Path(temp), max_iterations=2)
                self.assertEqual(cli.call_count, 1)
                self.assertFalse(record["execution_authorized"])
                if response is ask:
                    self.assertEqual(record["status"], "needs_clarification")
                    self.assertEqual(record["decision"], {
                        **ask, "candidate_id": None, "method_proposal": None, "expected_outcomes": [],
                    })
                else:
                    self.assertEqual(record["status"], "rejected")
                    self.assertNotIn("decision", record)
                    self.assertIn("expected_outcomes", record["invocations"][-1]["raw_response"])

    def test_experiment_target_requires_candidate_or_method_exclusively(self):
        response = role_response(DECISION)
        target = response["decision"]["target"]
        target["method_proposal"] = {"description": "A new test.", "measurement_cost": 1}
        with self.assertRaises(ValidationError):
            ProposalResponse.model_validate(response)

    def test_timeout_records_failure_without_calling_proposer(self):
        snapshot = read_replay(FIXTURE)
        with tempfile.TemporaryDirectory() as temp:
            with patch("research_factory.model_roles.subprocess.run",
                       side_effect=subprocess.TimeoutExpired("codex", 300)) as cli:
                path, record = propose(lambda: snapshot, Path(temp))
            self.assertEqual(cli.call_count, 1)
            self.assertEqual(record["status"], "rejected")
            self.assertIn("timed out", record["error"])
            self.assertEqual(record["invocations"][0]["id"], "results_analyst")
            self.assertTrue(path.is_file())
            self.assertIn("timed out", path.with_suffix(".md").read_text(encoding="utf-8"))

    def test_independent_review_forces_revision_before_known_case_proposal(self):
        snapshot = read_replay(FIXTURE)
        overclaim = {
            "evidence_sufficiency": "adequate",
            "findings": [{"claim": "Differential evolution improves the objective.",
                          "claim_type": "interpretation", "evidence_ids": ["pair-21", "pair-22"]}],
            "uncertainties": [], "competing_explanations": [],
        }
        review = {
            "verdict": "revise",
            "issues": [{"category": "missing_comparison", "severity": "major",
                        "explanation": "Seed 23 lacks a differential evolution result, so the matched effect is unknown.",
                        "evidence_ids": ["pair-23-incomplete"]}],
            "requested_changes": ["Classify the evidence as incomplete and avoid an overall method-effect claim."],
            "unresolved_questions": [],
        }
        accepted = {**ANALYSIS_ACCEPT, "unresolved_questions": ["What is the paired difference for seed 23?"]}
        responses = [overclaim, review, ANALYSIS, accepted, role_response(DECISION)]
        with tempfile.TemporaryDirectory() as temp, patch(
            "research_factory.proposals.invoke_role", side_effect=responses,
        ) as invoke:
            path, record = propose(lambda: snapshot, Path(temp))
            report = path.with_suffix(".md").read_text(encoding="utf-8")
        self.assertEqual(record["status"], "ready_for_review")
        self.assertEqual(record["analysis"]["evidence_sufficiency"], "incomplete")
        self.assertEqual(record["analysis_review"]["verdict"], "accept")
        self.assertEqual(record["analysis_review"]["unresolved_questions"], accepted["unresolved_questions"])
        self.assertEqual([call.args[0] for call in invoke.call_args_list], [
            "results_analyst", "results_analysis_reviewer", "results_analyst",
            "results_analysis_reviewer", "next_step_proposer",
        ])
        self.assertEqual(invoke.call_args_list[2].args[1]["previous_review"], review)
        self.assertEqual(invoke.call_args_list[4].args[1]["analysis"], ANALYSIS)
        self.assertEqual(invoke.call_args_list[4].args[1]["analysis_review"], accepted)
        self.assertIn("Evidence sufficiency `incomplete`", report)
        self.assertIn("Independent analysis review", report)
        self.assertIn("Seed 23 lacks a differential evolution result", report)

    def test_blocking_review_requires_a_concrete_correction(self):
        cases = [
            ({**ANALYSIS_ACCEPT, "verdict": "revise", "requested_changes": [" "],
              "unresolved_questions": ["Will this replicate?"]}, "request a concrete change"),
            ({**ANALYSIS_ACCEPT, "requested_changes": ["Recalculate the effect."]},
             "cannot leave major issues or requested changes"),
            ({**ANALYSIS_ACCEPT, "issues": [
                {"category": "incorrect_calculation", "severity": "major",
                 "explanation": "The subtraction is reversed.", "evidence_ids": ["pair-21"]},
            ]}, "cannot leave major issues or requested changes"),
        ]
        for review, expected in cases:
            with self.subTest(verdict=review["verdict"], expected=expected):
                with self.assertRaisesRegex(ValueError, expected):
                    _check_analysis_review(review, {"pair-21"})

    def test_collaborative_follow_up_feeds_revision_to_proposer_and_designer(self):
        snapshot = read_replay(FIXTURE)
        draft = {"methods": ["differential evolution"], "controls": [],
                 "primary_metric": "Best objective", "measurement_budget": 250, "stopping_rule": "250 evaluations"}
        revision = {"verdict": "revise", "findings": [], "requested_changes": ["Fix the seed."],
                    "unresolved_questions": []}
        updated = {**draft, "controls": ["Use seed 23."]}
        ready = {**revision, "verdict": "ready", "requested_changes": []}
        responses = [ANALYSIS, ANALYSIS_ACCEPT, role_response(DECISION), draft, revision,
                     role_response(DECISION), updated, ready]
        with tempfile.TemporaryDirectory() as temp:
            with patch("research_factory.proposals.invoke_role", side_effect=responses) as invoke:
                path, record = propose(lambda: snapshot, Path(temp), max_iterations=3)
            self.assertEqual(record["status"], "ready_for_review")
            self.assertFalse(record["execution_authorized"])
            self.assertEqual([entry["status"] for entry in record["iterations"]],
                             ["needs_revision", "ready_for_review"])
            self.assertEqual(invoke.call_args_list[5].args[1]["revision"]["previous_review"], revision)
            self.assertEqual(invoke.call_args_list[6].args[1]["revision"]["previous_design"], draft)
            for call in (invoke.call_args_list[4], invoke.call_args_list[7]):
                constraints = call.args[1]["brief"]["constraints"]
                self.assertIn(f"Original research question: {snapshot.question}", constraints)
                self.assertTrue(any(line.startswith("Final experiment review:") for line in constraints))
            self.assertEqual(invoke.call_count, 8)
            report = path.with_suffix(".md").read_text(encoding="utf-8")
            self.assertIn("## Experimental design", report)
            self.assertIn("Use seed 23.", report)
            self.assertIn("Reviewer verdict `ready`", report)
            self.assertIn("Pass 1 · `needs_revision`", report)
            self.assertIn("A future experiment requires separate approval.", report)

    def test_invalid_model_json_is_saved_without_accepting_decision(self):
        snapshot = read_replay(FIXTURE)

        def fake_codex(argv, **kwargs):
            Path(argv[argv.index("-o") + 1]).write_text('{"findings": []}', encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with tempfile.TemporaryDirectory() as temp:
            with patch("research_factory.model_roles.subprocess.run", side_effect=fake_codex) as cli:
                _, record = propose(lambda: snapshot, Path(temp))
            self.assertEqual(cli.call_count, 1)
            self.assertEqual(record["status"], "rejected")
            self.assertEqual(record["invocations"][0]["raw_response"], '{"findings": []}')

    def test_open_ended_method_is_advisory_and_requires_permission(self):
        snapshot = read_replay(FIXTURE).model_copy(update={"actions": []})
        method = {"description": "Test a new model configuration on the recorded starting data.",
                  "measurement_cost": 20}
        decision = {**DECISION, "candidate_id": None, "method_proposal": method}
        draft = {"methods": ["new configuration"], "controls": [],
                 "primary_metric": "Best objective", "measurement_budget": 20, "stopping_rule": "20 evaluations"}
        review = {"verdict": "ready", "findings": [], "requested_changes": [], "unresolved_questions": []}
        for permitted in (False, True):
            with tempfile.TemporaryDirectory() as temp, patch(
                "research_factory.proposals.invoke_role",
                side_effect=[ANALYSIS, ANALYSIS_ACCEPT, role_response(decision), draft, review],
            ) as invoke:
                path, record = propose(lambda: snapshot, Path(temp), open_proposals=permitted, max_iterations=3)
                self.assertFalse(record["execution_authorized"])
                if permitted:
                    self.assertEqual(record["status"], "ready_for_review")
                    self.assertEqual(invoke.call_count, 5)
                    self.assertIn(method["description"], path.with_suffix(".md").read_text(encoding="utf-8"))
                else:
                    self.assertEqual(record["status"], "rejected")
                    self.assertEqual(invoke.call_count, 3)

    def test_final_review_requires_consuming_a_positive_remaining_budget(self):
        for remaining, cost in [(5, 1), (1, 0), (0, 0)]:
            with self.subTest(remaining=remaining, cost=cost):
                self.assertEqual(final_experiment_constraints("Question", remaining, cost), [])

    def test_last_job_gets_review_and_one_correction_even_in_advisory_mode(self):
        snapshot = read_replay(FIXTURE).model_copy(update={"remaining_measurements": 1, "actions": []})
        decision = {**DECISION, "candidate_id": None, "method_proposal": {
            "description": "Measure a proxy.", "measurement_cost": 1,
        }}
        corrected = {**decision, "method_proposal": {"description": "Measure the endpoint.", "measurement_cost": 1}}
        design = {"methods": ["paired test"], "controls": [], "primary_metric": "difference",
                  "measurement_budget": 1, "stopping_rule": "One job"}
        review = {"verdict": "revise", "findings": ["An endpoint is available."],
                  "requested_changes": ["Use the endpoint."], "unresolved_questions": []}
        ready = {**review, "verdict": "ready", "requested_changes": []}
        responses = [ANALYSIS, ANALYSIS_ACCEPT, role_response(decision), design, review,
                     role_response(corrected), design, ready]
        with tempfile.TemporaryDirectory() as temp, patch(
            "research_factory.proposals.invoke_role", side_effect=responses,
        ) as invoke:
            _, record = propose(lambda: snapshot, Path(temp), open_proposals=True)
            self.assertEqual(record["status"], "ready_for_review")
            self.assertFalse(record["execution_authorized"])
            self.assertEqual(record["decision"], corrected)
            self.assertEqual(invoke.call_args_list[5].args[1]["revision"]["previous_review"], review)
            for call in (invoke.call_args_list[4], invoke.call_args_list[7]):
                self.assertIn(f"Original research question: {snapshot.question}", call.args[1]["brief"]["constraints"])

    def test_resume_reviews_saved_zero_acquisition_proposal(self):
        snapshot = read_replay(FIXTURE).model_copy(update={"remaining_measurements": 0, "actions": []})
        decision = {**DECISION, "candidate_id": None, "method_proposal": {
            "description": "Replay the recorded observations.", "measurement_cost": 0,
        }}
        draft = {"methods": ["matched replay"], "controls": [], "primary_metric": "Ranking agreement",
                 "measurement_budget": 0, "stopping_rule": "Review the existing observations once."}
        review = {"verdict": "ready", "findings": [], "requested_changes": [], "unresolved_questions": []}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            prior = root / "rejected.json"
            prior.write_text(json.dumps({
                "status": "rejected", "evidence_mode": "replay", "open_proposals": True,
                "snapshot_sha256": _digest(snapshot), "analysis": ANALYSIS, "decision": decision,
                "analysis_review": ANALYSIS_ACCEPT, "analysis_reviews": [ANALYSIS_ACCEPT],
                "invocations": [{"role_id": role, "status": "valid"}
                                for role in ("results_analyst", "results_analysis_reviewer",
                                             "next_step_proposer")],
            }), encoding="utf-8")
            with patch("research_factory.proposals.invoke_role", side_effect=[draft, review]) as invoke:
                _, record = propose(lambda: snapshot, root, open_proposals=True, max_iterations=3,
                                    resume_from=prior)
            self.assertFalse(any(line.startswith("Final experiment review:")
                                 for line in invoke.call_args_list[-1].args[1]["brief"]["constraints"]))
            self.assertEqual([call.args[0] for call in invoke.call_args_list],
                             ["experimental_designer", "plan_reviewer"])
            self.assertEqual(record["status"], "ready_for_review")
            self.assertFalse(record["execution_authorized"])
            self.assertEqual(record["decision"], decision)
            self.assertEqual(record["resumed_from"], str(prior.resolve()))
            with self.assertRaisesRegex(ValueError, "original evidence"):
                changed = snapshot.model_copy(update={"remaining_measurements": 1})
                propose(lambda: changed, root, open_proposals=True, max_iterations=3, resume_from=prior)

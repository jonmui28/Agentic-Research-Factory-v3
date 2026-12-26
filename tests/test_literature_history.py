"""Historical designs must screen candidates before the first agent invocation."""

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from research_factory import planning
from research_factory.cli import build_parser
from research_factory.literature_history import SourceLedger, fingerprint, screen
from research_factory.model_roles import _web_search_evidence
from research_factory.role_contracts import ResearchRequest

TARGET = {"title": "A concealed solution", "url": "https://arxiv.org/abs/2404.01234v1",
          "alternate_urls": ["https://doi.org/10.1234/target"], "first_public": "2024-04-01"}
PRIOR = {"url": "https://arxiv.org/abs/2402.01234v1", "title": "An earlier study",
         "published": "2024-02-12", "version_date": "2024-02-12",
         "date_source": "https://arxiv.org/abs/2402.01234v1", "text": "A useful prior method."}
REQUEST = ResearchRequest(question="How does error grow?", context="", constraints=[])


BRIEF = {"question": "Which method reaches the target in fewer measurements?",
         "hypotheses": ["Grid search may require fewer measurements."],
         "constraints": [], "open_questions": []}
DESIGN = {"methods": ["grid", "random"], "controls": ["Equal measurement budgets and starting bounds."],
          "primary_metric": "Measurements to target", "measurement_budget": 12,
          "stopping_rule": "Stop each arm after reaching the target or spending six measurements."}
REVIEW = {"verdict": "ready", "findings": ["The methods use equal budgets."],
          "requested_changes": [], "unresolved_questions": []}


class HistoricalTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.policy = self.root / "literature-policy.json"
        self.policy.write_text(json.dumps({"target": TARGET, "corpus": "candidates.json"}), encoding="utf-8")

    def run_design(self, documents, **kwargs):
        (self.root / "candidates.json").write_text(json.dumps(documents), encoding="utf-8")
        path, record = planning.draft_design(REQUEST, [], 12, self.root, **kwargs)
        ledger = json.loads(path.with_name("sources.json").read_bytes())
        self.assertEqual(record["source_ledger"]["sha256"], fingerprint(ledger))
        return record, ledger

    def test_dates_aliases_and_every_candidate(self):
        cases = [
            (PRIOR, "admitted"),
            (dict(PRIOR, url="https://arxiv.org/pdf/2404.01234v3.pdf?x=1"), "target"),
            (dict(PRIOR, title="A Concealed: Solution!"), "target"),
            (dict(PRIOR, url="https://dx.doi.org/10.1234/TARGET"), "target"),
            (dict(PRIOR, published="2024-04-01"), "on_or_after_cutoff"),
            (dict(PRIOR, published="2025-01-01"), "on_or_after_cutoff"),
            (dict(PRIOR, published="2024-02"), "unknown_publication_date"),
            (dict(PRIOR, version_date="2024-04-02"), "on_or_after_cutoff_version"),
            (dict(PRIOR, version_date=None), "unknown_or_inconsistent_version"),
            (dict(PRIOR, date_source=None), "missing_date_evidence"),
            (dict(PRIOR, url=PRIOR["url"][:-2]), "unversioned_preprint"),
            (dict(PRIOR, text="See arXiv:2404.01234v2"), "target_reference"),
            (dict(PRIOR, text="Updated at https://future.test/new"), "unapproved_reference"),
            (dict(PRIOR, url="https://arxiv.org/pdf/2402.01234v1"), "duplicate"),
        ]
        ledger, selected = screen({"target": TARGET}, [doc for doc, _ in cases], ["error"])
        self.assertEqual([item["decision"] for item in ledger["sources"]], [reason for _, reason in cases])
        self.assertEqual(selected, [{k: PRIOR[k] for k in ("title", "url", "text")}])

    def test_local_ranking_logs_even_omitted_hits(self):
        docs = [dict(PRIOR, url=f"https://papers.test/{i}", title=f"Article {i}") for i in range(10)]
        docs[-1]["text"] = "Noise propagation"
        ledger, selected = screen({"target": TARGET}, docs, ["noise propagation"])
        self.assertEqual(len(ledger["sources"]), 10)
        self.assertEqual(len(selected), 8)
        self.assertEqual(selected[0]["title"], "Article 9")
        self.assertEqual(ledger["sources"][8]["decision"], "input_limit")

    def test_stop_with_empty_screen_or_contaminated_input(self):
        with patch.object(planning, "invoke_role") as call:
            for docs in ([], [dict(PRIOR, published=None)], [dict(PRIOR, title=TARGET["title"])]):
                record, audit = self.run_design(docs)
                self.assertEqual(record["status"], "rejected")
                self.assertEqual(len(audit["sources"]), len(docs))
            record, _ = self.run_design([PRIOR], literature_queries=[TARGET["title"]])
            self.assertEqual(record["status"], "rejected")
            call.assert_not_called()

    def test_invalid_or_missing_policy_material(self):
        with self.assertRaises(ValueError):
            screen({"target": dict(TARGET, first_public="2024")}, [PRIOR], ["noise"])
        with self.assertRaises(ValueError):
            screen({"target": dict(TARGET, first_public="2024-06-01")}, [PRIOR], ["noise"])
        self.policy.write_text(json.dumps({"target": TARGET}), encoding="utf-8")
        with patch.object(planning, "invoke_role") as call, self.assertRaises(ValueError):
            planning.draft_design(REQUEST, [], 12, self.root, literature_queries=["noise"])
        call.assert_not_called()

    def test_null_policy_cannot_enable_legacy_corpus(self):
        self.policy.write_text("null", encoding="utf-8")
        legacy = [{key: PRIOR[key] for key in ("title", "url", "text")}]
        with patch.object(planning, "invoke_role") as call, self.assertRaises(ValueError):
            planning.draft_design(REQUEST, [], 12, self.root, literature_documents=legacy)
        call.assert_not_called()

    def test_downstream_evidence_is_checked_before_review(self):
        ledger = SourceLedger({"target": TARGET}, [PRIOR, dict(PRIOR, title="Later discovery",
                              version_date="2025-01-01")], ["error"])
        ledger.record_review({"sources": [{"url": PRIOR["url"], "title": PRIOR["title"], "id": "L1"}]})
        ledger.validate({"methods": ["Test an earlier method [L1]."]}, check_citations=True)
        for claim in ("Another source [L9]", "Later discovery", TARGET["title"], "https://future.test/notes"):
            with self.assertRaises(ValueError):
                ledger.validate({"methods": [claim]}, check_citations=True)

    def test_policy_cannot_be_replaced_for_a_single_call(self):
        alternate = self.root / "alternate.json"
        alternate.write_text(self.policy.read_text(encoding="utf-8"), encoding="utf-8")
        with patch.object(planning, "invoke_role") as call, self.assertRaises(ValueError):
            planning.draft_design(REQUEST, [], 12, self.root, literature_policy=alternate)
        call.assert_not_called()

    def test_unapproved_citations_stop_before_other_agents(self):
        for bad in (TARGET["url"], "https://example.test/new", "doi:10.1234/new", TARGET["title"]):
            with patch.object(planning, "invoke_role", return_value={"sources": [], "limitations": [bad]}) as call:
                record, _ = self.run_design([PRIOR])
                self.assertEqual(record["status"], "rejected")
                self.assertEqual(call.call_count, 1)
                self.assertNotIn("literature", record)

    def test_all_design_roles_get_only_eligible_evidence(self):
        source = {"id": "L1", "title": PRIOR["title"], "url": PRIOR["url"], "access": "full_text",
                  "finding": "Freeze the prediction protocol.", "applicability": "Use a held-out band."}
        literature = {"sources": [source], "limitations": []}
        responses = iter([literature, BRIEF, DESIGN, REVIEW])
        packets = []

        def fake_codex(argv, **kwargs):
            self.assertIn('web_search="disabled"', argv)
            self.assertIn("Use only the evidence", kwargs["input"])
            self.assertNotIn("concealed", kwargs["input"].lower())
            self.assertNotIn("future leak", kwargs["input"])
            self.assertNotIn("2404.01234", kwargs["input"])
            packets.append(json.loads(kwargs["input"].rsplit("\n\n", 1)[-1]))
            Path(argv[argv.index("-o") + 1]).write_text(json.dumps(next(responses)), encoding="utf-8")
            return subprocess.CompletedProcess(argv, 0, "", "")

        with patch("research_factory.model_roles.subprocess.run", side_effect=fake_codex):
            record, ledger = self.run_design([
                dict(PRIOR, title=TARGET["title"]), PRIOR, dict(PRIOR, text="future leak", version_date="2025-01-01")
            ])
        self.assertEqual(record["status"], "ready_for_review", record.get("error"))
        self.assertEqual(len(packets[0]["documents"]), 1)
        self.assertEqual(packets[2]["literature"], literature)
        self.assertEqual(packets[3]["literature"], literature)
        self.assertNotIn(TARGET["title"], json.dumps(record))
        rejected, eligible, late = ledger["sources"]
        self.assertEqual(eligible["cited_as"], ["L1"])
        self.assertEqual(len(eligible["sent_to"]), 3)
        self.assertEqual(rejected["sent_to"] + late["sent_to"], [])

    def test_offline_audit(self):
        (self.root / "candidates.json").write_text(json.dumps([PRIOR]), encoding="utf-8")
        args = build_parser().parse_args(["campaign", "screen-literature", "--literature-policy",
                                         str(self.policy), "--output", str(self.root / "audit.json")])
        with patch.object(planning, "invoke_role") as call:
            self.assertEqual(args.handler(args), 0)
            call.assert_not_called()
        self.assertEqual(json.loads((self.root / "audit.json").read_bytes())["sources"][0]["sent_to"], [])

    def test_live_ledger_tracks_uncited_hits_and_page_opens(self):
        actions = [{"type": "search", "query": "topic", "results": [{"url": "https://a.test/1"},
                                                                     {"url": "https://b.test/2"}]},
                   {"type": "open_page", "url": "https://c.test/3"}]
        events = [json.dumps({"type": "item.completed", "item": {"type": "web_search", "action": a}})
                  for a in actions]
        trace = {}
        _web_search_evidence("\n".join(events), trace)
        ledger = SourceLedger(None, None, ["topic"])
        ledger.record_search(trace)
        ledger.record_review({"sources": [{"url": "https://a.test/1", "title": "A", "id": "L1"}]})
        self.assertEqual([s["cited_as"] for s in ledger.data["sources"]], [["L1"], [], []])

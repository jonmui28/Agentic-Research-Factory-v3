"""Offline checks for the benchmark harness. No live provider required."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run as bench
from references import answers
from score import education_passes, evidence


class BreadthTests(unittest.TestCase):
    def test_repeats(self):
        self.assertEqual(len(bench.matrix()), 72)
        self.assertEqual(len(set(bench.matrix())), 72)
        self.assertEqual({c for c, _, _ in bench.matrix()}, set(answers()))

    def test_task_packets_are_paired(self):
        with tempfile.TemporaryDirectory() as tmp:
            for case, task in bench.tasks().items():
                packets = []
                for arm in bench.ARMS:
                    path = Path(tmp) / case / arm
                    bench.prepare(path, task, arm)
                    project = bench.workflow.load(path)
                    packets.append(bench.workflow_compiler._packet(path, project))
                    self.assertEqual(project.skill_rounds, 2 if arm == "develop" else 0)
                self.assertEqual(packets[0], packets[1])
                self.assertEqual(packets[0], packets[2])

    def test_windows_call_accounting(self):
        bench.local.calls = []
        bench.observe("subprocess.Popen", (None, "codex exec --ephemeral -", None, None))
        bench.observe("subprocess.Popen", ("codex", ["codex", "exec"], None, None))
        bench.observe("subprocess.Popen", ("python", ["python", "skill_worker.py"], None, None))
        self.assertEqual(bench.local.calls, ["codex", "codex", "worker"])

    def test_negative_result_checks(self):
        expected = answers()["education"]
        result = {"decisions": {"pass": dict(expected, status="estimated")},
                  "limitations": ["No causal interpretation"]}
        self.assertTrue(education_passes(result, expected))
        result["decisions"]["pass"]["difference"] *= -1
        self.assertFalse(education_passes(result, expected))
        result["decisions"]["pass"]["difference"] *= -1
        result["limitations"] = []
        self.assertFalse(education_passes(result, expected))

    def test_execution_and_tampering(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            bench.model_roles.freeze_agents(path / "agents.json")
            with patch.object(bench.workflow_compiler, "discover", side_effect=AssertionError):
                r = bench.trial(path, ("education", "fixed", 1))
            root = path / r["id"]
            self.assertEqual(evidence(root, r), 0)
            self.assertTrue(education_passes(r["artifacts"]["observational"], answers()["education"]))
            saved = next(root.glob("runs/_workflows/*/observational.json"))
            saved.write_text(json.dumps({"status":"tampered"}))
            with self.assertRaisesRegex(ValueError, "mismatch"):
                evidence(root, r)


if __name__ == "__main__":
    unittest.main()

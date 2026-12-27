"""Factory-level regression checks, without a remote service."""
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from research_factory import measurement_tracking as exports, tracking
from research_factory.cli import build_parser


HOST = "https://tracking.example.org"


class HostedMetricsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "research-factory.toml"
        self.project.write_text(
            f'[project]\nexperiment_id = "nickel"\n[mlflow]\ntracking_uri = "{HOST}"\nexperiment_name = "Alloys"\n',
            encoding="utf-8",
        )
        self.result = self.root / "results1.json"
        self.receipt = self.root / "receipt1.json"
        self.client = Mock()
        self.client.search_runs.return_value = []
        self.client.get_experiment_by_name.return_value = None
        self.client.create_experiment.return_value = "21"
        self.client.create_run.return_value.info.run_id = "run-1"
        for name, value in (("installation_uri", HOST), ("_mlflow_client", self.client), ("_assert_server", None)):
            hook = patch.object(tracking, name, return_value=value)
            hook.start()
            self.addCleanup(hook.stop)
        self.measure(0.75)

    def measure(self, score):
        self.result.write_text(json.dumps({"observations": {"score": score}, "details": {"note": "private"}}))
        self.checksum = hashlib.sha256(self.result.read_bytes()).hexdigest()
        self.receipt.write_text(json.dumps({"outputs": {"results.json": self.checksum, "secret.log": "private"},
                                            "hostname": "private", "slurm_job_id": "37", "python": "3.11.1"}))

    def send(self, verdict="accept"):
        return exports.publish_reviewed_result(self.root, "addition", self.result, self.receipt, {"verdict": verdict})

    def test_approved_numerics_and_minimal_receipt_retry(self):
        sent = []
        self.client.log_artifact.side_effect = lambda run, file: sent.append(json.loads(Path(file).read_bytes()))
        self.assertEqual(self.send(), "run-1")
        self.assertEqual(sent, [{"outputs": {"results.json": self.checksum}, "slurm_job_id": "37", "python": "3.11.1"}])
        self.assertEqual(self.client.log_batch.call_args.kwargs["metrics"][0].value, 0.75)
        self.assertNotIn("private", str(self.client.mock_calls))
        self.client.set_terminated.assert_called_once_with("run-1", "FINISHED")
        self.client.search_runs.return_value = [Mock(info=Mock(run_id="run-1", status="FINISHED"))]
        self.assertEqual(self.send(), "run-1")
        self.client.create_run.assert_called_once()
        self.client.log_artifact.assert_called_once()

    def test_unaccepted_mismatch_and_nonfinite_are_blocked(self):
        with self.assertRaises(ValueError):
            self.send("revise")
        self.result.write_text("{}")
        with self.assertRaises(ValueError):
            self.send()
        for value in (True, "private", float("nan"), float("inf")):
            self.measure(value)
            with self.assertRaises(ValueError):
                self.send()
        self.client.create_run.assert_not_called()

    def test_no_rerouting_and_private_worker_keeps_its_files(self):
        with patch.object(tracking, "installation_uri", return_value="https://other.example.org"):
            self.assertIsNone(self.send())
            self.client.create_experiment.assert_not_called()
        with tracking.prepare_tracking(self.root, "nickel").run("receipt", {}) as run:
            run.log_artifact(self.result)
            run.log_artifacts(self.root)
            run.log_parameters({"text": "private"})
            run.log_metrics({"accuracy": 1.0})
        self.client.log_artifacts.assert_not_called()
        self.client.log_artifact.assert_not_called()
        self.client.log_param.assert_not_called()
        self.client.log_metric.assert_called_once()
        local = tracking.TrackedRun("local", "now", None, self.client)
        local.log_artifacts(self.root)
        self.client.log_artifacts.assert_called_once_with("local", str(self.root))

    def test_benchmark_cli_logs_only_scores_and_keeps_json(self):
        output = self.root / "example.json"
        args = build_parser().parse_args(["benchmark", "--seeds", "13", "--steps", "1",
                                          "--policies", "random_search", "--output", str(output)])
        self.assertEqual(args.handler(args), 0)
        self.assertEqual(len(json.loads(output.read_bytes())["policies"]), 1)
        self.assertEqual(len(self.client.log_batch.call_args.kwargs["metrics"]), 3)
        self.client.log_artifact.assert_not_called()
        self.client.log_artifacts.assert_not_called()

    def test_failed_publication_retries_a_saved_result(self):
        self.client.log_batch.side_effect = RuntimeError("offline")
        with self.assertRaisesRegex(RuntimeError, "offline"):
            self.send()
        self.client.set_terminated.assert_called_once_with("run-1", "FAILED")
        self.client.search_runs.return_value = [Mock(info=Mock(status="FAILED"))]
        self.client.log_batch.side_effect = None
        self.send()
        self.assertEqual(self.client.set_terminated.call_args.args[1], "FINISHED")

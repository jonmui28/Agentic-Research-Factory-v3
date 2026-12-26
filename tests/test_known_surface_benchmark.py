import unittest

from research_factory.benchmarking import run_known_surface_benchmark


class KnownSurfaceBenchmarkTests(unittest.TestCase):
    def test_paired_policies_use_equal_budget_and_stay_within_bounds(self):
        report = run_known_surface_benchmark(seeds=[3, 11], steps=5)
        self.assertEqual(report["benchmark_id"], "known-quadratic-1d-v1")
        self.assertEqual(report["problem"]["known_optimum"], {"x": 0.7, "y": 0.0})
        self.assertEqual(set(report["policies"]), {"random_search", "gp_expected_improvement"})
        for summary in report["policies"].values():
            self.assertEqual(len(summary["runs"]), 2)
            for run in summary["runs"]:
                self.assertEqual(run["measurements"], 5)
                self.assertGreaterEqual(run["final_regret"], 0.0)
                self.assertTrue(all(0.0 <= point["x"] <= 1.0 for point in run["trace"]))

    def test_fixed_seed_replay_is_deterministic(self):
        first = run_known_surface_benchmark(seeds=[7], steps=4)
        second = run_known_surface_benchmark(seeds=[7], steps=4)
        self.assertEqual(first["policies"], second["policies"])
        self.assertEqual(first["source_sha256"], second["source_sha256"])

    def test_invalid_benchmark_inputs_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "positive integer"):
            run_known_surface_benchmark(seeds=[1], steps=0)
        with self.assertRaisesRegex(ValueError, "unique"):
            run_known_surface_benchmark(seeds=[1, 1])


if __name__ == "__main__":
    unittest.main()

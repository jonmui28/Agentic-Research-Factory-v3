"""Repeatable policy benchmark on a one-dimensional known-answer problem."""

from __future__ import annotations

import hashlib
import math
import statistics
import sys
from pathlib import Path
from typing import Iterable

import numpy as np
import sklearn

from . import __version__
from .generic_campaign import _decision


BENCHMARK_ID = "known-quadratic-1d-v1"
_LOWER = 0.0
_UPPER = 1.0
_OPTIMUM_X = 0.7
_OPTIMUM_Y = 0.0
_INITIAL_X = (0.0, 0.5, 1.0)
_POLICIES = ("random_search", "gp_expected_improvement")


def _objective(x: float) -> float:
    """Hidden from the policy; used only by the benchmark evaluator."""
    return -((x - _OPTIMUM_X) ** 2)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _run_policy(policy: str, seed: int, steps: int, target_regret: float) -> dict:
    charter = {
        "goal": {
            "question": "Find the maximum observed y using one controllable input.",
            "objective": {"name": "y", "direction": "maximize"},
        },
        "inputs": {"x": [_LOWER, _UPPER]},
        "observations": ["y"],
        "budget": {"max_total_measurements": len(_INITIAL_X) + steps,
                   "max_new_measurements": steps},
        "policy": {"type": policy, "seed": seed},
    }
    rows = [
        {"inputs": {"x": x}, "observations": {"y": _objective(x)}, "source": "initial"}
        for x in _INITIAL_X
    ]
    trace = []
    target_hit_step = None
    for step in range(1, steps + 1):
        decision = _decision(charter, rows, step, Path.cwd())
        if decision["action"] != "measure":
            break
        x = float(decision["inputs"]["x"])
        y = _objective(x)
        rows.append({"inputs": {"x": x}, "observations": {"y": y}, "source": "measured"})
        best_y = max(row["observations"]["y"] for row in rows)
        regret = _OPTIMUM_Y - best_y
        trace.append({"step": step, "x": x, "y": y, "regret": regret})
        if target_hit_step is None and regret <= target_regret:
            target_hit_step = step

    best = max(rows, key=lambda row: row["observations"]["y"])
    best_y = best["observations"]["y"]
    return {
        "policy": policy,
        "seed": seed,
        "measurements": len(trace),
        "best_x": best["inputs"]["x"],
        "best_y": best_y,
        "final_regret": max(0.0, _OPTIMUM_Y - best_y),
        "target_hit_step": target_hit_step,
        "trace": trace,
    }


def run_known_surface_benchmark(
    *,
    seeds: Iterable[int] = range(10),
    steps: int = 20,
    target_regret: float = 0.0001,
    policies: Iterable[str] = _POLICIES,
) -> dict:
    """Compare supported policies under equal budgets without running measurements.

    The policy sees only its charter and observed input/output pairs. The
    evaluator retains the objective and optimum and computes simple regret.
    This function creates no campaign state and makes no MLflow calls.
    """
    seed_values = list(seeds)
    policy_values = list(policies)
    if not seed_values or any(isinstance(seed, bool) or not isinstance(seed, int) or seed < 0
                              for seed in seed_values):
        raise ValueError("Supply one or more nonnegative integer seeds.")
    if len(seed_values) != len(set(seed_values)):
        raise ValueError("Benchmark seeds must be unique.")
    if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1:
        raise ValueError("Benchmark steps must be a positive integer.")
    if isinstance(target_regret, bool) or not isinstance(target_regret, (int, float)) or not math.isfinite(target_regret) or target_regret < 0:
        raise ValueError("Target regret must be a finite nonnegative number.")
    if not policy_values or any(policy not in _POLICIES for policy in policy_values):
        raise ValueError(f"Policies must be selected from: {', '.join(_POLICIES)}.")
    if len(policy_values) != len(set(policy_values)):
        raise ValueError("Benchmark policies must be unique.")

    policy_path = Path(__file__).with_name("generic_campaign.py")
    benchmark_path = Path(__file__)
    summaries = {}
    for policy in policy_values:
        runs = [_run_policy(policy, seed, steps, float(target_regret)) for seed in seed_values]
        regrets = [run["final_regret"] for run in runs]
        summaries[policy] = {
            "runs": runs,
            "mean_final_regret": statistics.fmean(regrets),
            "median_final_regret": statistics.median(regrets),
            "target_hit_rate": sum(run["target_hit_step"] is not None for run in runs) / len(runs),
        }

    return {
        "benchmark_id": BENCHMARK_ID,
        "factory_version": __version__,
        "runtime": {
            "python": sys.version.split()[0],
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
        },
        "source_sha256": {
            "policy": _sha256(policy_path),
            "benchmark": _sha256(benchmark_path),
        },
        "problem": {
            "objective": "y = -(x - 0.7)^2; maximize y",
            "bounds": {"x": [_LOWER, _UPPER]},
            "known_optimum": {"x": _OPTIMUM_X, "y": _OPTIMUM_Y},
            "initial_observations": [
                {"x": x, "y": _objective(x)} for x in _INITIAL_X
            ],
            "new_measurements_per_run": steps,
            "target_regret": float(target_regret),
        },
        "seeds": seed_values,
        "policies": summaries,
    }

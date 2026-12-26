# Benchmark factory policy changes

Use the known-solution policy benchmark to compare decision-policy changes
without consuming the project’s measurements, calling a measurement script, or writing
to MLflow. It evaluates the same `_decision` function used by local campaigns
against a fixed, deterministic one-dimensional objective:

```text
y = -(x - 0.7)^2,  x in [0, 1]
```

The policy receives only the approved input bounds, objective direction, and
observations. The evaluator keeps the optimum and computes simple regret after
an equal measurement budget. Seeded random search is included as a baseline;
Gaussian-process expected improvement is evaluated on the same seeds.
The default target-hit threshold is a simple-regret value of `0.0001`.

Run it from the factory checkout and environment being evaluated:

```powershell
.\.venv\Scripts\research-factory.exe benchmark --steps 20 --seeds 1 2 3 4 5
```

Save JSON output to compare two revisions:

```powershell
.\.venv\Scripts\research-factory.exe benchmark --steps 20 --seeds 1 2 3 4 5 --output benchmark-v3.json
```

Compare `mean_final_regret`, `median_final_regret`, and `target_hit_rate` for
the same seeds and budget. The report includes the policy-source hash, runtime
versions, and every proposed point so a change can be traced and replayed.
The command is a policy benchmark, not a claim about scientific performance
on a research dataset or a substitute for the campaign runner's approval, measurement, ledger,
or MLflow integration checks.

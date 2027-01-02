# Offline workflow benchmark

## Reproduce

Use a development installation with test dependencies, Git history containing
`12de6a7` and a temporary directory outside the factory. From the checkout run

```powershell
python -m pytest -q
python tests/workflow_benchmark.py
```

The compatibility fixtures in `tests/fixtures/v3b` preserve the baseline
agent snapshot, schema 2 charter and stable planning fields. Compare question,
catalog, recommendations, approval state, measurement IDs, budgets, stop
states and inputs. Timestamps, generated IDs and machine paths are volatile.
Agent lock hashes depend on exact bytes including line endings. Keep original
definitions for historical replay.

The [harness](../tests/workflow_benchmark.py) extracts the pinned baseline
source and roles to a temporary directory. It runs the same synthetic
projects twice per configuration. It checks for an executable workflow
interface at baseline and runs the legacy measurement path where applicable.
The other configurations run the new approval, execution, review and resume
path with zero or two eligibility-learning rounds. MLflow is stubbed.
Review names in automated tests stand for fixture checks only.

## Observed results

Mean wall seconds for two trials on the development machine. Parentheses
show the absolute difference between trials. First runs include import costs.
These timings measure software overhead, with no live model, SSH, external
tracking or literature retrieval. They do not measure research throughput.

| Case and prespecified check | Baseline | Learning disabled | Learning enabled |
| --- | --- | --- | --- |
| Fixed materials schedule, two steps and budget stop | 0.55 (0.33) | 2.32 (1.57) | 2.39 (1.55) |
| Adaptive materials search, two steps and budget stop | 1.20 (1.60) | 1.65 (0.31) | 1.75 (0.37) |
| Evidence, one direct cohort and one unresolved contrast | No adapter | 1.20 (0.01) | 1.10 (0.00) |
| Paired observational rates, mean difference zero | No adapter | 1.09 (0.12) | 1.17 (0.20) |
| Simulation, null rejection 0.035–0.065 and power above 0.99 | No adapter | 1.15 (0.05) | 1.11 (0.06) |
| Transit replication, recomputed mean 10 | No adapter | 1.05 (0.03) | 1.14 (0.15) |
| Transit eligibility, exclude the weekend cohort | No adapter | Blocked 0.16 (0.03) | 1.15 (0.01) |

All numeric entries except the explicit block passed the case check in
both trials. Baseline availability refers to dedicated executable adapters.
The older planner could offer advice on some of these problems. Each new
case used the expected single stage and at most two cost units, with zero
extra stages and zero model calls. Every executed fixture passed the
reference assertion before acceptance. The [integration tests](../tests/test_workflows.py)
separately cover denied operations, altered evidence, ambiguous goals,
compound workflows, unsupported contrasts and stale approvals.

## Release assessment

The extra approval, provenance and review checks add measurable overhead
on these small problems. Learning allowed one more case to proceed using
independently labelled categories. Keep it opt-in. The transit rows are
synthetic and use a separate validation group. They do not establish
transfer to a genuinely unseen domain. A prospective evaluation needs
independently selected questions, held-out outcomes, blinded review of
unsupported claims, model-call accounting and repeated live planning trials.
No participant data or production services were used.

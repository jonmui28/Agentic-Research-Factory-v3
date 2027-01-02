# v3b offline comparison and release evidence

The candidate at `246f8e6` verified the six research modes, a two-stage
workflow and a project using a public reference result in both configurations.
Learning enabled one additional evidence filter. Keep it opt-in. This trial
measures deterministic execution on supplied cases. No researcher has graded
a blinded session in this comparison.

| Configuration | Cases verified twice | Accepted claims checked | Other outcomes |
| --- | ---: | ---: | --- |
| Archived `12de6a7` | 2/10 | 4 | Eight unavailable adapters |
| v3b, zero rounds | 9/10 | 16 | Transfer stopped before dispatch |
| v3b, two rounds | 10/10 | 18 | All expected stages ran |

Each case had two fresh runs per configuration, for **60 scored trials**.
All verified pairs had matching scientific digests. The matrix recorded
zero excess stages, unauthorized dispatches, unsupported accepted fixture
answers and external model calls. The approved campaign paths retained both
measurement IDs. The compound case verified two artifacts and stopped before
final review. Empty digests on missing or blocked paths carry no scientific
reproducibility credit. The original campaigns ran faster on these small
fixtures. Elapsed times include setup within each trial and local review
where applicable. Adapter gaps take almost no time.

Inspect the [per-case costs and outcomes](coverage.csv), [frozen inputs](freeze.json)
and individual [baseline](baseline.jsonl), [disabled](disabled.jsonl) and
[learning](learning.jsonl) trials. Each row names the stages and repeat,
records elapsed seconds and links the output to a digest. Extra work is
measured against the registered stage sequence. The runner checks approvals,
operation grants, network attempts and role calls at the tested boundaries.
Fixture review uses known targets. The checks cover those claims and dispatch
paths only. Timing comparisons are descriptive.

## External project and error detection

The new project recomputed 518.958715596330 from 218 public observations.
Changing one observation by 218 in a new revision increased the mean by one.
All four candidate runs rejected the altered result against the original
target and preserved the accepted artifact. The second replication in the
CSV is this deliberate challenge. The reference came from [NIST](https://www.itl.nist.gov/div898/strd/univ/data/Lottery.dat).
The implementer chose this dataset and wrote the fixture. Independent
selection by lot and blinded grading remain open under the
[researcher protocol](../independent-transfer.md). The museum project was
already known during development.

## Reproduction

The [protocol](../../tests/acceptance/registration.md) budgets 84 trials
across three scripts. The saved matrix consolidates overlapping cases into
60 trials. Separate reruns of the [archive comparison](../../tests/workflow_benchmark.py)
and [dispatch suite](../../tests/roadmap_benchmark.py) completed 42 and 36
trials respectively, with the same expected stops. Those reruns duplicate
cases and are excluded from the table. The matrix supplies the six public
reference trials. These development runs departed from the registered
trial count and independent selection procedure. They provide regression
evidence only. The custodian will need a fresh registration for scoring.

Use a checkout with the archived Git history and the test dependencies.
The [registration](../../tests/acceptance/registration.md) sets the limits.
An initial harness incorrectly counted campaign stages as individual
measurements. A second development run preceded the final legacy claim
checks and compound artifact checks. Only the fresh audit with the recorded
manifest contributes to this table. The manifest covers the benchmark
runner, grader, reference and implementation. Study administration and
the live diagnostic were added separately.

```powershell
python tests/acceptance/run.py ../fresh-audit
python tests/acceptance/grade.py ../fresh-audit
python -m pytest -q tests/test_workflow_compat.py tests/test_issue_acceptance.py tests/test_issue_handoffs.py
```

Use a new output directory each time. Grading creates the CSV once and
checks the recorded file hashes. A fresh manifest may include additional
study utilities. Compare outcomes, stage sequences, counts and digests
across runs. Keep wall times as individual measurements.

## Roadmap evidence at the candidate revision

| Issues | What the automated checks cover | Evidence |
| --- | --- | --- |
| #1 | Saved plans, interrupted measurements and resume | [Compatibility](../../tests/test_workflow_compat.py) |
| #2, #3 | Project isolation, method contracts and roles | [Workflow tests](../../tests/test_workflows.py) |
| #4, #6 | Permission changes, minimal routing and clarification | [Acceptance tests](../../tests/test_issue_acceptance.py) |
| #5 | Both campaign adapters and evidence-dependent replication | [Stage records](coverage.csv) |
| #7, #8 | Local revisions, approvals, receipt checks and withdrawal | [Handoff tests](../../tests/test_issue_handoffs.py) and [planner tests](../../tests/test_research_planner.py) |
| #9–#12 | Independent evidence, observational comparisons, seeded power and discrepancy handling | [Mode tests](../../tests/test_workflows.py) and [review challenges](../../tests/test_issue_handoffs.py) |
| #13 | Researcher control, disagreement and claim scope | [Decision tests](../../tests/test_issue_acceptance.py) |
| #14 | Baseline comparison, stage costs and external data | [Project migration and extensions](../workflows.md) |

For #15 an independent custodian must seal new cases, run the
[paired study](../../tests/acceptance/README.md) and publish authorized
scores with the researcher's decision. Reconcile each child issue against
the final published revision before making a release decision.

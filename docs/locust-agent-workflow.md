# Agent research workflow with Locust Python execution

Use the factory's agents to narrow the research question, review public
literature, draft and review the design, analyze recorded evidence, and
propose the next experiment. Use Locust to execute approved Python jobs
and produce evidence for those agents.

## Plan with agents

Use `campaign design`. Both v2 and v3 accept repeated `--literature-query`
arguments for live public literature search. v3 also accepts
`--literature-corpus sources.json` for review of fixed public excerpts. The
corpus is a JSON list of objects with `title`, `url`, and `text` fields. The
literature agent can cite only supplied sources in this mode.

The experiment designer and plan reviewer both receive the literature
review. A retrospective design can use `--max-measurements 0` when it
reuses existing observations. Reviewable design records are advisory.

## Submit a pinned Python job to Locust

Put a script and its explicitly named input files next to a manifest:

~~~json
{
  "schema_version": 1,
  "plan_id": "copper-benchmark",
  "script": "compute.py",
  "inputs": ["observations.dat"],
  "args": ["observations.dat"],
  "outputs": ["evidence.json", "audit.json"]
}
~~~

The script starts in the staged job directory on a Slurm worker. All names
are basenames. The job uses the existing Locust SSH worker profile for the
account, partition, time limit, memory limit, and Python interpreter.

~~~powershell
research-factory locust-python approve --job job.json --ssh-profile locust.json --phrase 'APPROVE copper-benchmark'
research-factory locust-python run --job job.json --ssh-profile locust.json
~~~

The approval fingerprints the manifest, script, input files, worker, and
resource profile. Changes require a fresh approval. The same approved job
recovers its existing Slurm ID and outputs. The collector imports the
declared files, logs, and a receipt with file hashes. Full campaigns can
use the existing `campaign run --ssh-profile` route with an `ssh_slurm` charter.

## Return compact evidence to the agents

Use `campaign propose --evidence evidence.json` to run interpretation and
future experiment planning on the recorded results. In v3, the analysis
reviewer runs before the proposer. Have the worker calculate numerical
metrics. Include controls, sample counts, matching, and failures in the
summary, and retain detailed evidence separately.

## Execute one retrospective follow-up

Start with the saved `proposal.json` for an accepted open-method proposal.
Keep its `evidence.json` beside it. Choose the local dataset and the Locust
profile that set the scope of the one reserved analysis job.

```text
research-factory follow-up prepare --proposal prior/proposal.json --data input.csv --description "One row per specimen" --ssh-profile locust.json --output-dir follow-up
research-factory locust-python approve --job follow-up/job/job.json --ssh-profile follow-up/job/profile.json --phrase "APPROVE <plan_id>"
research-factory follow-up finish --proposal prior/proposal.json --output-dir follow-up
```

Preparation asks the designer and reviewer to turn the proposed test into a
bounded analysis. The integrator drafts local-only Python. Inspect the code
before using the exact plan identifier emitted by preparation. The finish
command checks the original proposal, data and design, retrieves the
approved job result, and sends the prior and follow-up evidence through the
analyst and independent reviewer. The final assessment records that this
analysis reused the dataset and exhausts the follow-up budget.

Pass `--reference-code` with the previously reviewed Python when the
follow-up must preserve an estimator. The integrator receives that explicit
reference, and the preparation record stores its hash. The generated job
still contains one inspected script and the declared data input.

When a follow-up varies a single assumption, pass `--baseline-checks` when
preparing it. Declare each check's output `key`, a `source` with the accepted
`evidence_id` and field `path`, and optional `abs_tol` and `rel_tol` numeric
tolerances. The default is exact equality. For example, the following checks
the recomputed sample count against the original result.

```json
[
  {"key": "sample_count", "source": {"evidence_id": "primary-result", "path": ["sample_count"]}}
]
```

The job returns the controls in `baseline_observations`. The approved request
binds the check definitions and the original values to the job. The runner
writes `baseline-checks.json` beside the receipt and blocks final synthesis
when a required control is missing or differs beyond tolerance. Use this
option when the follow-up makes a same-estimator comparison.

### Carry an approved baseline into a follow-up

For a same-data follow-up, freeze the original single-program Locust job,
its reviewed design, and a description of the intended change. The command
verifies the original approval and result receipt, then saves the original
Python, reviewed method, and selected observations. Declare the numeric
encoding, how any derived cohort was constructed, the estimator, and what
the follow-up holds fixed in the specification.

```json
{
  "input_encoding": "UTF-8 CSV with scientific notation in numeric fields.",
  "cohort": "Include all complete paired specimens.",
  "estimator": "Average the paired differences with equal weights.",
  "held_fixed": ["Original CSV, pairing rules, and difference direction."],
  "change": "Report the median of the same paired differences.",
  "metrics": [{"key": "pairs"}, {"key": "benefit", "abs_tol": 1e-8}]
}
```

```powershell
research-factory follow-up freeze-baseline --job original/job.json --design original-design.json --spec continuation.json --output-dir baseline
```

Pass `--analysis-contract baseline/analysis-contract.json` to
`follow-up prepare` together with the usual proposal, data and Locust
profile. This supplies the original design and source to planning, coding,
and any repair. The approved job includes the original analysis as the
importable `baseline_analysis.py` module. Selected baseline observations
are available to the gate. The follow-up program recomputes them in
`baseline_observations` before its result can reach interpretation.
The original data bytes, program, and contract are bound to approval.

A failed baseline comparison blocks interpretation and permits one
separately approved repair. A matching baseline checks the declared
observations. Review the program and any membership diagnostics for
preservation of the underlying scientific comparison.

### Verify scientific behavior with independent fixtures

CSV follow-ups pass the literal ordered header to both the coding agent and
the repair agent. Use `follow-up prepare --csv-schema schema.json` to
supply optional types and units. Names and order must match the file.

```json
{
  "columns": [
    {"name": "mode", "type": "category"},
    {"name": "gross", "type": "number", "unit": "kWh"},
    {"name": "kg", "type": "number", "unit": "kg"}
  ]
}
```

The job binds this schema to its approval. The runner checks the header
before launching the analysis and records the approved and observed
headers in execution failure diagnostics. The repair agent receives the
diagnostic and the schema. Types and units describe the data to the agent.

To draft fixtures from an already reviewed plan, pass the ordered CSV schema
and the meaning of each field to `draft-scientific-checks`. For example:

```powershell
research-factory draft-scientific-checks --design path/to/design.json --description "One row per production lot with the process group, inspected count, and defect count." --column group --column inspected --column defects --output-dir path/to/checks
```

The reviewer drafts the fixtures and expected observations. A separate
calculator call receives the reviewed plan and synthetic rows. It derives
the expected observations without seeing the reviewer's answers. The command
exports corroborated fixtures in a version 2 `suite.json` and records disagreements and
file hashes in `check-design.json`. If no fixture is corroborated, it
writes the audit and returns exit code 2. Shared model assumptions can
survive corroboration. Audit consequential checks against a trusted
calculation before approving a compute job.

Attach a drafted suite with `follow-up prepare --scientific-checks` and
supply its originating `design.json` through `--reviewed-design`. Preparation
binds the reviewed design, suite, and fixture bytes to the staged job.

Pass `--scientific-checks suite.json` to `follow-up prepare`. The plan
reviewer can identify checks on the estimand and conditions that should
prevent an estimate. The coordinator freezes the expected observations and
places each fixture beside the suite. The integrator receives the scientific
requirements. Fixture inputs and expected values stay with the approved
compute job.

```json
{
  "schema_version": 2,
  "timeout_seconds": 30,
  "cases": [
    {
      "id": "missing_target_cell",
      "data": "missing-duty.csv",
      "expected": {"identified": 0},
      "absent": ["savings_kwh", "meets_threshold"]
    }
  ]
}
```

Each fixture runs the exact approved program with the normal request
format and the fixture substituted for the primary dataset. New suites
use exact comparisons by default. With `draft-scientific-checks
--metric-tolerances tolerances.json`, you can supply reviewed absolute
tolerances for continuous metrics as a JSON map such as
`{"mean_kwh": 1e-8}`. Leave counts, flags, and verdicts exact. Existing
version 1 suites continue to use their recorded per-fixture `abs_tol`.
All fixtures must pass before the primary analysis runs. When baseline
controls are configured, v3 checks them before final synthesis.

After a recorded failure, `research-factory follow-up repair` accepts the
same `--proposal` and `--output-dir` as `finish`. It stages one repair with
the original design and reports the failing check and metric names to the
integrator. Review and approve the new manifest under `job-repair/`, then
run `follow-up finish` again. The result remains blocked if the repair fails.

# From a question to a verified procedure

A project can use typed requirements offline, or ask a model to draft them.
Use the [workflow guide](workflows.md) for project setup, review and execution.

## Choose a planning path

For unrestricted projects that explicitly allow both `model` and `network`,
run the following from the project directory.

```powershell
research-factory workflow discover
$blueprint = Read-Host "Checked blueprint digest"
research-factory workflow plan --blueprint $blueprint --model-developer
```

Discovery sends the question, goal, context, hypotheses, reference text,
constraints, open decisions, declared input names, available methods and
any advisory route to the compiler. With `share_input_layouts: true`, it
also sends a bounded JSON shape summary including object keys, array sizes
and sample types. Keep this off for sensitive keys or category names.
It saves a draft under
`plans/_blueprints/`. Review every transcription, sampling assumption and
comparison. A changed prompt or reference invalidates the draft. To correct
a draft, revise the source and rediscover or specify the requirements offline.

The compiler distinguishes available procedures, missing methods, missing
evidence, authorization, clarification, infeasibility and protocol design.
A missing method outside the supported development families stays unresolved.
A protocol has no runnable steps. A discrimination protocol lists rival
explanations, predictions, arms, controls, the changed factor, a decision rule
and residual uncertainty. Structural checks detect duplicates and multiple
declared changes. Reviewers still judge whether the comparisons actually
separate the explanations.

The default blocks unresolved requirements. Use `--partial` only after
checking that a separately declared evidence, development or adaptation gap is independent of
the executable work. It remains visible in the plan and report. This flag
cannot waive a missing procedure input, required permission, open decision
or reviewed route dependency.

## Compose a new calculation

The compiler can propose `calculation@1` with output `analysis`. It maps
field paths into an arithmetic specification. Inspect variable order,
units, denominators and comparison direction. A source path of `$` means
the whole JSON document. A path such as `van.1.litres` reads an array
element by zero-based index. File paths remain project-relative.

For a local example, put `{"electricity":245,"delivered":70}` in
`meter.json` and use this `research.json` in the same project.

```json
{
  "schema_version": 1, "revision": "1", "author": "Analyst",
  "question": "How many kWh per parcel were used this month?",
  "goal": "Measure depot-wide energy intensity",
  "allow": ["statistics"], "skill_rounds": 2,
  "stages": [{"mode": "calculation", "source": "meter.json"}],
  "analysis": {
    "kind": "formula", "paths": ["electricity", "delivered"],
    "equations": [{"label": "kWh per parcel", "expression": "x0 / x1"}]
  }
}
```

The offline compiler produces a stack program from the specification.
With explicit model development the developer receives formulas and
variable count, prior candidate and failed checks. Literal constants in
expressions are visible to the developer. The worker accepts decimal
constants, indexed variables and binary arithmetic only. No user source
code runs. Tests are frozen before development. A separate rational
evaluator checks synthetic data and approved project inputs. The approved
procedure, source file and worker are pinned. A zero round budget allows
verified project-local reuse. The survey-specific import and maturity
commands do not transfer these arithmetic programs.

| Analysis kind | What the factory supplies | Independent check |
| --- | --- | --- |
| formula | Up to eight named expressions over 32 bound numbers | Exact rational evaluation of the reviewed expression tree |
| allocation | Uniform integer bounds, additive term and one linear budget, at most 100,000 combinations | Separate exact feasibility and minimum search |
| spectrum | Evenly spaced data, integer Fourier grid, 1,999 shuffled maxima | Direct sine and cosine projections on the same permutations |
| spatial | Inverse squared distance, strict threshold and leave-one-out absolute error | Separate weighted sums for all predictions |
| sources | `source_audit@1` with `screen`, a list of IDs and verbatim excerpts in context | Checks unique passages, dates, locators and dependency order against the records |

The planner supplies mappings and formulas. The numerical kernels are
maintained code. An independent arithmetic check cannot establish that a
formula answers the scientific question. The source audit assumes reviewed
chronological order and citation labels. Human reviewers judge meaning and
should withhold claims about missing records. Draft verification text can
suggest additional checks beyond what the artifact contains. Report only
checks actually performed.

## Try a restricted, offline calculation

Create these two files in a new test project. No model access is needed.

**research.json**

```json
{
  "schema_version": 1,
  "question": "Did the share of digitized pages discussing parks increase?",
  "goal": "Report the change and uncertainty within the digitized frame.",
  "author": "Fixture author",
  "revision": "1",
  "restricted": true,
  "allow": ["statistics"],
  "skill_rounds": 2,
  "inputs": {"pages": "pages.json"},
  "requirements": [{
    "objective": "Compare page shares between years",
    "capability": "estimation@1",
    "input_key": "pages",
    "expected_output": "contrast",
    "verification": "Recompute using stratum sizes and exact tail probabilities.",
    "route_steps": [],
    "needs": "procedure"
  }]
}
```

**pages.json**

```json
{
  "estimand": "share",
  "first": "1890",
  "second": "1910",
  "sampling": "uniform_without_replacement",
  "rows": [
    {"group":"1890","stratum":"hit","population":30,"sample":20,"positive":18},
    {"group":"1890","stratum":"other","population":270,"sample":20,"positive":4},
    {"group":"1910","stratum":"hit","population":90,"sample":20,"positive":18},
    {"group":"1910","stratum":"other","population":510,"sample":20,"positive":1}
  ]
}
```

Run `research-factory workflow plan`. Inspect the plan and versioned bundle
in `plans/_skills/executable/stratified_share@1/` before separate approval.
The comparison is second minus first. Model-transcribed four-digit years
are put in ascending order with a disclosed correction if needed. Explicit
files preserve the supplied order.

The method expands each sampled binary rate by its stratum population.
For shares it divides by total group population. Use `"estimand": "total"`
for expanded counts. The two groups need known, mutually exclusive and
exhaustive strata, uniform sampling without replacement within each stratum
and comparable outcome labels. Limits are 40 strata, 500 sampled units and
one million population units per stratum. The worker may time out on
expensive inputs. It inverts hypergeometric tails with a Bonferroni
adjustment over all strata. Opposite endpoints give conservative simultaneous
95% bounds on the change. In the example the estimates are 27% and 17.75%.
The change is −9.25 percentage points with bounds from −43 to +29. The
direction is inconclusive. Coverage of undigitized pages remains unknown.

To test a claimed number, replace `requirements` in the manifest with
the following `stages` entry, keeping the other project fields.

```json
{
  "stages": [{
    "mode": "estimation",
    "source": "pages.json",
    "claims": [{"field": ["second", "point"], "value": 0.17875}]
  }]
}
```

The incorrect value blocks acceptance after execution. Inspect
`numeric_checks` in the result for the recalculated number and source hash.
Fields are ordered object keys and zero-based list indices. Absolute
tolerance defaults to 1e-9 and is capped at 0.001. This checks declared
fields across workflows. It does not parse every number in prose or
independently establish the truth of supplied data.

## Development and reuse

The verifier freezes five synthetic cases before development. The default
developer assembles a local formula. The optional model developer receives
the estimand, prior formula and failed metric identifiers. Its language
has five numeric columns and three operations, sum, multiplication and
division. The fixed Python interpreter uses an isolated process and a
15-second timeout. The formula cannot request files, imports or tools.
The interpreter boundary applies to this language only. Existing campaign
scripts still require separate trust and approval.

One to four rounds permit development. Zero permits reuse only. Repeated
failures stop the loop. A verified skill stores input and output schemas,
assumptions, references, programs, trial history, tests and implementation
hashes. The verifier uses SciPy tail probabilities independently of the
worker's integer arithmetic. It also checks the final interval and direction
on the approved input. Any mismatch stops execution.

```powershell
research-factory workflow skill-status --estimand share
research-factory workflow import-skill --from-project ../source --estimand share --reviewer $reviewer --note "Verified the same sampling design in both projects"
```

Run import in the receiving project. Both projects must allow statistics.
The import copies a rechecked numerical bundle and records provenance,
review and sample fingerprints locally. It grants no permissions or plan
approval. Keep sensitive details out of review notes.

| Level | Evidence required |
| --- | --- |
| L0 | No executable candidate recorded |
| L1 | An attempted implementation without registration |
| L2 | Passed independent synthetic verification in this project |
| L3 | Accepted runs on two distinct sets of counts in this project |
| L4 | Explicit transfer from a project with two accepted inputs, then acceptance on new counts in the receiving project |

Repeated labels and revisions do not create new evidence. Status uses the
latest local verdict for each run and a snapshot of the source at transfer.
These levels describe recorded use. They do not certify general scientific
validity or promote anything into a global catalog. Reviewer names are
local attestations. Source or role changes invalidate previous plan digests.
Use the original pinned checkout for historical locked campaigns and
prepare fresh plans for the updated version.

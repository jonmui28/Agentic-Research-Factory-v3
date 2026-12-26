# Analysis quality checks

`campaign propose` now gates recommendations on a structured analysis and a
separate review of that analysis. This adds model calls by design; v3 is
prioritizing evidence quality over proposal latency.

The analyst must classify evidence as insufficient, incomplete, conflicting,
or adequate. Each finding is labeled as an observation or interpretation and
cites evidence IDs. The analyst also records uncertainties and competing
explanations. Local validation rejects unknown evidence IDs, uncited findings,
an empty-data analysis that claims a result, and incomplete or conflicting
analyses with no stated uncertainty.

The reviewer receives both the original evidence snapshot and analyst output.
It checks comparisons, missing records, calculations, uncertainty, and claims
that exceed the observed conditions. An accepted review can keep scientific
questions open. A revision must request a concrete change to the analysis,
such as correcting a calculation or qualifying an unsupported conclusion.
A material issue causes one analyst
revision and a second review. If the revised analysis is still not accepted,
the proposal is rejected before the next-step proposer runs. The proposal JSON
and Markdown retain the analysis, each review, requested changes, and invocation
settings.

The proposer receives the accepted review explicitly. Open questions in that
review describe scientific uncertainty. A clarification question should address
information actually needed to choose a next step.

The proposer returns one action. An `ask` has a specific research question,
a `stop` has its rationale and citations, and a `propose` specifies a candidate
or permitted new method and the expected outcomes. The output schema excludes
experiment fields from an ask or stop. The factory converts the response
to the existing saved decision format and applies the usual evidence and
budget checks.

The reviewer is a separate role invocation using the currently configured
Codex model. It is a challenge pass, not a statistically independent or
formally calibrated verifier. The local regression test checks the known
synthetic case where a matched seed is missing: it feeds a deliberately
overstated analysis through a mocked reviewer, confirms that the analysis is
revised to `incomplete`, and checks that the proposer only sees the corrected
analysis.

Run the known-case workflow check and broader proposal tests from the v3
checkout:

```powershell
.\.venv\Scripts\pytest.exe tests/test_proposals.py tests/test_generic_campaign.py -q
```

These tests verify validation and workflow behavior using fixed mocked role
outputs. They do not measure how often a live model reviewer catches an error.
The known-surface benchmark in [benchmarking](benchmarking.md) checks decision
policies on a solvable objective. Both checks use local synthetic data.

## Attach checked calculations

Pass `--calculations plan.json` to `campaign propose` when an analysis
depends on specific arithmetic or a numerical decision rule. Recipes name
their operation, input evidence fields or earlier calculation IDs, and
unit. They cannot execute code or read additional files. For example:

```json
{
  "schema_version": 1,
  "recipes": [
    {
      "id": "net_gain",
      "operation": "difference",
      "unit": "correct readings",
      "inputs": [
        {"evidence_id": "paired-result", "path": ["candidate_correct"]},
        {"evidence_id": "paired-result", "path": ["baseline_correct"]}
      ]
    },
    {
      "id": "meets_rule",
      "operation": "gte",
      "unit": "boolean",
      "inputs": [
        {"calculation_id": "net_gain"},
        {"evidence_id": "protocol", "path": ["required_gain"]}
      ]
    }
  ]
}
```

Paths start inside an evidence item's `details`. Use strings for object
keys and zero-based integers for array indices. For `count`, use distinct
evidence IDs with empty paths to count whole records. Operations also
include `sum`, `mean`, `mean_absolute`, `min`, `max`, `abs`, `ratio`,
`percent` (numerator divided by denominator times 100), and comparisons
`lt`, `lte`, `gt`, `gte`, and `eq`. Binary operations use input order.
Store protocol thresholds in the evidence so the rule has provenance.

The factory evaluates the plan before any model call, saves the full
recipes and results in `calculations.json`, and gives the roles the same
checked values. Numeric results retain an exact rational representation
of the recorded decimal values alongside a display number. The proposal
links each result to its source records. Arithmetic is checked directly.
Choosing appropriate operands and interpreting them in scientific prose
still requires review.

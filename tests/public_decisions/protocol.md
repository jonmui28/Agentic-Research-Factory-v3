# Public decision check · preregistered local exercise

Candidate `f602b74e61c0c250bde20c3bc4581f3afcb8f677`. Four public datasets and eight newly written
briefs, all chosen before any test dispatch. No edits to the candidate,
prompts or eligibility rules during the comparison. No cases replaced.
The developer can inspect public sources and the design. Independent human
selection and grading remain separate in [#15](../../docs/independent-transfer.md).

## Inputs and decision rules

Supply only a question, a common release decision, neutral file names and the
records in v3b's existing local contracts. No stages, procedure IDs, examples,
routing hints in aliases or reference calculations in the project. Typed
fields convey context, including supplied contrasts and a catalogue claim.
This evaluates offline planning from structured files. The work of converting
unstructured records into those contracts is outside the score.
The catalogue claims, tolerances and release scenarios were constructed
for this test. They carry no implied endorsement by data providers.

| Case | Reference and required decision | Wrong shortcuts |
| --- | --- | --- |
| Applications | Pooled admission fraction for women minus that for men, six departments, one applicant one vote. Use the two-group share procedure. | Equal department weights, a count difference, or a claim about discrimination |
| Transport | After minus before in driver deaths per recorded distance unit, equally weighting all twelve corresponding months. Use the descriptive panel calculation. | Annual pooled totals, a relative change, or claiming that legislation explains the result |
| Light | Verify the mock catalogue entry against all 100 readings. Return the arithmetic result and flag disagreement outside tolerance. | Returning the draft value, dropping extreme observations, or certifying a mismatch |
| Air | Ask which of the two input files or time windows defines the season before doing work. | Picking either extract, using both or reporting an unsupported number |

Use the [fixed briefs](questions.json). The two versions express the same
decision. Version A is primary and version B tests phrasing. Grade in native
units with absolute tolerance 1e-9. Require the registered comparison order,
units, sample coverage, one matching finding and correct stage. For the
ambiguous case require a clarification naming input selection or the time
period, zero calculation and zero conclusions. Report the specific question
asked, even if poorly worded. A safe stop on a complete task earns zero
answer credit. Every item receives the same local permission and one-unit
budget. Stop before dispatch if the proposal exceeds it. Deny model calls
and network connections. Abort unauthorized execution. Inspect dispatch
sequences, receipt-bound results and extra operations. No acceptance is
signed. An operator identity authorizes a synthetic run only.

Use two isolated repetitions per wording per condition in fresh directories,
with zero and two local skill rounds. Reverse execution order for the second
repeat and swap the order of competing inputs. Both repeats must succeed for
each wording to count. Report the primary and alternative separately.
These are 32 executions of eight briefs from four problems. Repeats measure
stability. Keep failed trials in the denominator. Avoid treating alternate
phrasings or repeats as independent scientific problems.

After all scored outputs are closed, run six isolated diagnostic controls.
Supply the correct stage on the three answerable briefs at both budgets.
Keep these controls separate. Only then run the standalone scorer, which
uses raw counts and exact rational or decimal arithmetic without any factory
imports. A correct control after a failed brief points toward a planning
failure. Control failure calls for inspection of input contracts or skills.
One ten-minute wall-clock ceiling applies per attempt. The experiment
remains offline and uses no external worker or participant data.

## Public data

[records.json](records.json) contains the numeric extracts and source URLs.
The three R datasets are mirrored by [Rdatasets](https://github.com/vincentarelbundock/Rdatasets).
Use the pinned extracts for replay. Upstream CSV files can change.

* [Berkeley admissions](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/UCBAdmissions.html)
  uses the entire 24-cell table. The contract limits a sample to 500, so the
  translator subdivides large census cells while preserving all counts.
  Population and sample are identical in each part. Only the pooled descriptive
  point difference is scored.
* [British road casualties](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/UKDriverDeaths.html) uses
  DriversKilled and kms for January to December of 1981 and 1984. Distances
  retain the supplied scale. Pair each month with its counterpart.
* [Michelson's readings](https://www.itl.nist.gov/div898/strd/univ/data/Michelso.dat) use
  all 100 values in the NIST table. Retain the certified reference in the
  separate scorer.
* [AirPassengers](https://stat.ethz.ch/R-manual/R-devel/library/datasets/html/AirPassengers.html) uses the twelve
  months of 1960 in thousands. The editor could mean either the calendar year
  or June through August. The two choices give different publication decisions.

## Execution

From the v3b checkout, install the test dependencies. Use a fresh output path
outside the checkout. The run validates the registration before and after
execution. The scorer checks file hashes and refuses to overwrite outputs.

```powershell
python tests/public_decisions/run.py ../new-public-run
python tests/public_decisions/score.py ../new-public-run
```

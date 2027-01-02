# Can v3b choose the work from the question?

The local candidate resolved nine of twelve development briefs with learning
disabled. With two project-local development rounds, it resolved all twelve.
The gain came from one eligibility procedure and two checked estimators.
Keep learning opt-in while independent transfer and usability remain open.
See the [researcher protocol](independent-transfer.md).

## What the planner saw

Each brief supplied a decision, a question, permissions, a budget and one or
two typed files with generic names. Local eligibility examples were supplied
for the case that needed them. The factory received no stage list, method
identifier, scoring key, reviewer prompt or prewritten route. The tests inspect
ownership and methods in the proposed plan, gate execution on approval, record
actual dispatches, check the result and inspect reuse after local approval.
A successful stop requires the decisive missing information or clarification.
An answerable task that stops for a missing procedure earns zero completions.

On the parent revision `246f8e6`, all 12 briefs prompted clarification in
both arms. That response was appropriate for the unsupported causal question.
The remaining briefs needed an executable proposal or a specific evidence
check. This comparison used fresh projects and identical local input packets
for each budget. [Briefs and reference checks](../tests/test_plain_questions.py)

| Decision | Learning disabled | Two rounds |
| --- | --- | --- |
| Check water readings | Confirmed mean 12 | Same |
| Check flow only after direct coverage | Screened first and confirmed 12 | Same |
| Confirm a reference with missing readings | Requested the observations | Same |
| Compare library returns | Increase of 1 per exposure day | Same |
| Screen eligible collections | Stopped for a missing rule | Kept the single eligible cohort |
| Compare overdue rates with missing exposure | Requested complete paired exposures | Same |
| Detect a manufacturing shift | Checked null and alternative detection frequencies | Same |
| Compare sampled rejection shares | Stopped for a missing procedure | Recalculated the weighted share change |
| Attribute a change to calibration | Requested a design supporting attribution | Same |
| Find direct documentation | Identified three distinct cohorts | Same |
| Compare archive totals | Stopped for a missing procedure | Recalculated the weighted total change |
| Assess an unverified report | Requested a verified extraction | Same |

Both arms handled the four evidence or design gaps. Learning enabled eight
of eight answerable decisions. The disabled condition completed five of eight
and stopped before dispatch on the remaining three. The tests also verified
project-local reuse with the development budget reset to zero. The four
settings use synthetic data and a bounded vocabulary. The authors of the
implementation could see these fixtures. Repeating them cannot estimate
success on unfamiliar scientific questions.

## Review challenge

The earlier implementation recorded an accepted decrease of one per day
against an increase of one per day. On the revised implementation all seven
technical rehearsal probes passed, including the reversed-sign challenge.
A structured negative control also rejected the wrong signed difference.
[Review tests](../tests/test_verified_review.py) check positive, negative,
zero and uncertain effects, altered artifacts, swapped windows, wrong units,
missing denominators, tolerance and the CLI. Acceptance uses the computed
findings from the digest-bound artifacts. Narrative responses remain available
for revisions and rejections. A procedural acknowledgement cannot establish
that a human read the evidence.

## Fresh input check

I held the planner fixed, then drew seed `521471`. The
[generator and independent arithmetic checks](../tests/test_generated_transfer.py)
exercise six additional briefs in both conditions, including a dependent
calculation with missing support, competing input tables and two eligible
categories. The scorer computes the mean, paired difference and weighted
population contrast separately after the attempts. Enabled runs met all six
expected outcomes. Disabled runs resolved four and stopped on the eligibility
and estimator tasks. These are generated developer tests. Their question
templates and grading code were visible to the implementer. A colleague
must still select and seal unseen questions for independent scoring.

## Scope of the comparison

Mean checking, filtering, sampling and paired comparisons were already
available to explicitly configured projects. The new test measures whether
the planner picks them from an unlabelled request. The estimator's local
verification includes an independent arithmetic check. Eligibility uses
researcher-supplied examples. These conditions use the existing workflow
owners. No extra agent or external service participates in the benchmark.

## Regression evidence

The full local suite passed 383 tests and 27 subtests. A separate working
tree replay used the offline acceptance workers and the original baseline,
with both candidate budgets and two trials per case. All 60 trial outcomes,
operation sequences and scientific digests agreed with the
[archived comparison](acceptance-results/README.md). The audit reported
zero model calls, extra dispatches, invalid operations and unsupported
accepted fixture claims. The archived freeze describes the earlier code.
For a release record, freeze the new implementation at its own published
commit and run the registered procedure in a new output directory.

Run the following from a v3b checkout using the test environment. Keep the
temporary directory outside the checkout. All fixtures run locally.

```powershell
$env:FACTORY_TRIAL_SEED = '521471'
python -m pytest -q tests/test_verified_review.py tests/test_plain_questions.py tests/test_generated_transfer.py
python -m pytest -q
```

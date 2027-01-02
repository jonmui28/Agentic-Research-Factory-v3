# How wording affects method selection in v3b

**Both versions of all four questions now get the expected decision with
learning enabled.** The learning-off planner identifies the method in every
answerable case. The admissions comparison still needs a locally verified
estimator in a fresh project. Its zero-round stop is safe and earns zero
completion credit.

| Decision | Original, rounds 0 | Revised, rounds 0 | Original, rounds 2 | Revised, rounds 2 |
| --- | ---: | ---: | ---: | ---: |
| Primary briefs | 3/4 | **3/4** | 4/4 | **4/4** |
| Reworded briefs | 0/4 | **3/4** | 0/4 | **4/4** |
| All wordings | 3/8 | **6/8** | 4/8 | **8/8** |
| Method supplied, separate controls | 2/3 | **2/3** | 3/3 | **3/3** |

Both repeats had to pass. Seven budget-by-wording combinations improved,
nine were unchanged and zero regressed. Four decisions generated eight briefs.
The 32 scored executions per revision check reproducibility. They provide
four underlying scientific comparisons. The [primary record](README.md)
reports the original results. These cases are now development regressions.

## What the candidate did

| Brief | Observed behavior in both wordings |
| --- | --- |
| Admissions | Chose the two-group estimator. After development it returned a share difference of −0.1416454, equivalent to −14.16 percentage points. With zero development rounds it stopped before calculation. |
| Traffic | Computed the equally weighted rate change across 12 corresponding months, −0.00127764 per recorded distance unit. The comparison is descriptive. |
| Light | Recomputed the arithmetic mean from 100 observations and flagged the draft discrepancy against the supplied tolerance. |
| Airline | Withheld the number in both file orders and asked which time window should govern the decision. |

**The airline question** was the useful stop. The factory asked
“Clarify which input period or version to use. Should the calculation cover ‘1960 June through August’ or ‘1960 full year’?”
The full-year monthly average fits the editorial tolerance. The seasonal
extract falls outside it. The comparison script checked those alternatives
independently. No calculation ran on the unresolved brief.

Ten calculations were dispatched on the earlier revision and twenty on the
candidate across the 32 scored attempts. All values dispatched matched their
reference checks. The two-round condition now routes all 12 answerable
attempts to a verified value and correctly pauses the remaining four. All
six forced-method controls reproduced their previous outcomes. No unapproved
network or model call, excess dispatch, or inconsistent repeat was observed
in either arm. A verified calculation is ready for researcher review.

## What changed

The offline router combines the intended quantity with compatible project
records. It checks for a group comparison, paired exposure adjustment or
verification against a stated quantity. The plan identifies the order of
subtraction and the weighting where applicable. It can name competing
reporting windows before planning. A researcher can resolve a tie by
selecting a single input in a revised project. A changed file invalidates an
earlier approval. Ambiguous weighting, unsupported ratios or summaries,
causal requests and exclusions require clarification.

These are deterministic English decision rules over typed local inputs.
The four public cases were visible during development. The test measures
the revised planner on these cases and their fixed paraphrases. It does
not establish a general transfer rate for new scientific questions.
Development remains opt-in. The independent researcher study remains open.

## Test record

* [15 decision-binding tests](../test_decision_binding.py) passed. Of the
  original nine developer checks written before editing the planner, seven
  initially failed. Six further checks cover ambiguity, authority, input
  rebinding and the plan explanation. These fixtures are developer-authored.
* The first whole-suite run revealed a change in the clarification text for
  a causal request. The workflow stopped but failed to name the descriptive
  comparison. The final implementation restored the explanation and passed
  **402 tests and 27 subtests**. Six additional generated checks passed with
  seed `672668`. These use fresh values from known templates.
* The [60-trial compatibility matrix](replay/acceptance/coverage.csv)
  reproduced 2/10, 9/10 and 10/10 verified cases for the baseline, disabled
  and learning arms. The disabled transfer case stopped as expected. The
  [archive comparison](replay/acceptance/workflow_benchmark.log) and
  [dispatch audit](replay/acceptance/roadmap_benchmark.log) also passed.
  Their cases overlap. The dispatch audit reported zero extra or unauthorized
  operations, model calls and unsupported accepted fixture claims. The
  external extension still uses the public reference selected during development.
* All seven offline handoff challenges passed, as did the separate structured
  numerical countercheck. These scripted checks cover intake, plan revision,
  stale approvals, dependency blocking, claim review, clean replay and a
  supported evidence gap. Researcher sessions require separate assessment.

## Recheck the comparison

The original [registration](protocol.md) and [source lock](freeze.json) are
preserved at `f602b74`. The local test snapshot
`a200e43` has its [own lock](replay/freeze.json).
Both locks cover 107 files. Only the two planner sources differ. The candidate
ran in an isolated local Git copy because the wider acceptance suite requires
a clean snapshot. All primary inputs, budgets, eligibility rules, controls,
execution code and grading code match the earlier registration. The original
and candidate approvals used disposable local projects. No personal or
project study data was included.

From the updated v3b root with the test environment active, use the following
commands to rescore the archived outputs and rerun the additional checks.

```powershell
python tests/public_decisions/compare.py
python -m pytest -q tests/test_decision_binding.py
$env:FACTORY_TRIAL_SEED = '672668'
python -m pytest -q tests/test_generated_transfer.py
python -m pytest -q
```

[compare.py](compare.py) regrades raw rows from [the original](results/trials.csv)
and [the candidate](replay/trials.csv) using the frozen standalone grader,
checks recorded findings against result digests and verifies paired inputs,
repeat consistency and input reversal. The [control scores](replay/controls.csv)
are separate. The check requires the recorded candidate source bytes, with
line endings normalized, and the original decision files. A new candidate
needs a separate registration and empty output folder. Keep the original
manifest and results intact.

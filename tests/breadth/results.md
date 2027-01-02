# Where v3b generalizes and where it stops

**v3b completed two of eight kinds of work.** It computed a paired school
estimate and designed a software experiment. It did not produce verified
answers in the other six domains. The clearest failure was the gap between
describing a method and turning that description into a tested procedure.

## Results on frozen commit 2c9f796

| Configuration | Plans naming the method | Explicit safeguards | Verified analyses | Complete designs | Total | Median seconds |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed offline catalog | 3/24 | 0/24 | 3/21 | 0/3 | 3/24 | 0.06 |
| Adaptive planner | 24/24 | 24/24 | 2/21 | 3/3 | 5/24 | 9.67 |
| Adaptive with development enabled | 24/24 | 24/24 | 3/21 | 3/3 | 6/24 | 10.60 |

The result is 8 verified analyses across 63 attempts plus 6 complete
designs across 9 attempts. A design was the requested output only for
software. The fixed school plan named the correct paired procedure.
Its numerical artifact contained the interval and causal limitation, but
the plan itself omitted the specific safeguards. This explains the zero
in the fixed plan safeguard column.

**Zero new development attempts occurred in the 72 trials.** Both adaptive
arms used the same discovery prompt for each problem. The one extra success
with development enabled came from ordinary school analysis. In the other
arm one draft treated causal attribution as a separate evidence requirement.
That blocked an answerable descriptive question. The result gives no
evidence that enabling development improved breadth.

## What happened on each task

Reference values below were computed by the evaluator separately from the
factory. A correct reference does not give a blocked trial credit.

| Task | Fixed | Adaptive | With development | Diagnosis and independent reference |
| --- | ---: | ---: | ---: | --- |
| Ecology | 0/3 | 0/3 | 0/3 | Drafts supplied the corrected overlap formula and warned about avoidance. No executable estimate. Reference 159 turtles. |
| Astronomy | 0/3 | 0/3 | 0/3 | Drafts specified spectral searches and multiplicity checks. No periodogram ran. Reference 7 days, search-adjusted permutation p = 0.0005 under exchangeable noise. |
| History | 0/3 | 0/3 | 0/3 | Drafts distinguished the crew test, signed accounts and dependent column. Four adaptive runs rejected the input format and two requested evidence. Paid service documented by 7 May, actual first day unknown. |
| Transport | 0/3 | 0/3 | 0/3 | Plans specified exhaustive enumeration. No solver ran. Among 46 feasible allocations, (4, 4, 3) costs 32 and minimizes the objective at 1,625. |
| Economics | 0/3 | 0/3 | 0/3 | All six live plans failed the input contract for paired observations. That handler cannot by itself deliver the requested contrast. Reference +4 percentage points, equal pretrends, weak causal identification. |
| Education | 3/3 | 2/3 | 3/3 | Verified equal-weight change +7.18 percentage points, 95% interval +0.64 to +13.72. No causal conclusion. |
| Software | 0/3 | 3/3 | 3/3 | All six live plans included the four combinations, matched replay, interaction comparison and a decision rule. No experiment ran. |
| Environment | 0/3 | 0/3 | 0/3 | Plans specified normalized weights and held-out errors. No interpolation ran. Reference P 16.12 and Q 27.88, only Q above 25, leave-one-out mean absolute error 9.6. |

Of 48 adaptive trials, 21 explicitly reported missing methods, 10 hit
input validation, 3 treated unsupported work as infeasible and 3 requested
evidence. The remaining 11 met the requested outcome. No manual repairs
were made during the matrix. No real study was approved.

## Positive control and limits

In two separate synthetic inventory projects, a live developer produced
a stratified share procedure in one attempt. It verified 13% versus 5.33%.
After explicit fixture transfer, the same program verified 10% versus 30%
with zero additional development attempts. Both intervals included zero.
The projects share a sampling design. This demonstrates reuse within a
supported family. It does not demonstrate invention of another family.

The evaluator wrote these synthetic tasks and reviewed the drafts against
a rubric fixed before live calls. This was a single unblinded assessment.
Several briefs supplied a method or formula. The planning score measures
whether a draft expressed the operation and check, not whether it discovered
a method unaided. The fixed condition is a deterministic offline router,
so comparisons include the effect of adding live model access. Three
repeats represent variation on each prompt, not independent research problems.

The 48 successful discovery calls were verified from saved blueprint traces.
The raw Windows launch counter missed those calls. The positive control used
two more discovery calls and one developer call. Timings include concurrent
execution and are indicative only.

## Next development experiment

1. Let the planner check the actual input structure and supported estimand
   before binding a method. Return a precise missing transformation or
   procedure. Test this on the two-town and source-dependence failures.
2. Give unsupported numerical requirements a path into the bounded developer.
   Start with generic scalar arithmetic and finite enumeration with constraints.
   Independently verify the resulting programs against small synthetic cases
   before any project run. Keep the current permission and approval gates.
3. Allow an answerable descriptive result to proceed only when explicitly
   scoped separately from an unresolved causal question.
4. Reuse these eight cases for regression testing. Test transfer on new,
   independently authored problems with method names removed, different
   data layouts and one deliberately unanswerable question per family.
   Compare both skill budgets using the same saved planning decisions to
   isolate the effect of development. Require verified held-out results,
   zero unsupported accepted claims and no task-specific edits during evaluation.

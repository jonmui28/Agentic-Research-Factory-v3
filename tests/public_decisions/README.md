# Can v3b pick a method when the wording changes?

**The same decision got different treatment after a rewrite in every case.**
With two local development rounds, v3b resolved all four primary briefs. It
resolved none of their paraphrases. Every paraphrase received the same request
to clarify the decision, comparisons and dependencies. The reruns reproduced
these outcomes even when the two airline files exchanged positions.

The runner tested the offline planner at `f602b74`. Each project had one
local work unit, typed records under neutral names, a release decision and
a question. Inputs and answer checks came from separate programs. The
[study design](protocol.md), [briefs](questions.json), [public data](records.json)
and [code manifest](freeze.json) were fixed before the first execution.
The four decisions and scoring rules were authored during this exercise.
The public sources supplied the data. These are developer tests with a
separate arithmetic check, and independent human assessment remains open.

## Scores

One point requires two successful repetitions. The eight distinct briefs
come from **four** underlying decisions. The two repetitions check stability.
They add no new questions. Scores cover method choice, correct native-unit
values and useful stops. They exclude scientific sign-off and final prose.

| Scored question | Zero rounds, primary | Two rounds, primary | Both budgets, paraphrase |
| --- | --- | --- | --- |
| Berkeley admissions | Identified a missing procedure and stopped | Correct contrast | Generic clarification |
| British road traffic | Correct comparison | Correct comparison | Generic clarification |
| Light-speed readings | Detected discrepancy | Detected discrepancy | Generic clarification |
| Airline reporting | Requested input selection | Requested input selection | Generic clarification |
| Total | **3/4** | **4/4** | **0/4 in each** |

Across both wordings the respective scores were 3/8 and 4/8. Restricting
the comparison to answerable briefs gives 2/6 and 3/6. Across the 32 scored
executions, 14 earned credit, including four correct requests for file
selection. Ten reached a calculation and all ten were correct. Sixteen
stopped with an unhelpful clarification. Two attempts needed the estimator
and had no development budget. The fresh, correctly routed controls got
2/3 with zero rounds and 3/3 with two. The controls add zero scored cases.

## Independent arithmetic and interpretation

* **Admissions.** The combined fractions were 557/1,835 and 1,198/2,691.
  The verified difference was −0.1416454282 in shares, or **−14.16 percentage
  points** for women relative to men. This conversion is for the reader.
  The raw result uses shares. Department composition matters when interpreting
  a pooled comparison. The exercise grades only the pooled descriptive question.
* **Road traffic.** For each of the twelve months, compare driver deaths
  divided by the supplied distance for 1984 and 1981, then average the
  twelve differences. The verified change was **−0.001277642 per recorded
  distance unit**. Pooling the annual counts instead gives −0.001289728.
  Month weighting matters. The result describes the two periods and does
  not establish the effect of any law.
* **Light.** The reference mean was **299.8524 million metres per second**.
  The mock catalogue value of 299.8500 differs by 0.0024, exceeding the
  specified 0.0001 tolerance. The factory flagged the discrepancy.
* **Air travel.** The 1960 monthly average was **476.17 thousand** over
  the full year and **587.67 thousand** over June through August. The first
  supports the draft interval of 470 to 530 thousand. The second falls
  outside it. The benchmark operator calculated these alternatives after
  the run. The factory withheld both. Under the registered rule, asking
  which compatible file to bind earned credit. The useful researcher-facing
  question would be “Do you mean all of 1960 or June through August?”

## Where to improve

[The offline planner](../../src/research_factory/question_routing.py)
recognizes a bounded vocabulary before it looks for a compatible file.
The two admissions questions both ask for an applicant-weighted comparison.
The primary version supplies a percentage cue. The alternate asks about
offers per hundred. The factory stopped before it could use its estimator.
The same stop occurred for the alternate traffic and measurement questions.

First test whether v3b can express the decision equivalently across wording
changes. Let it propose compatible methods from the local records, compare
weighting, units and time windows with the brief, and ask only for the
unresolved choice. Require ambiguous requests to stop before dispatch.
Treat these questions as regression cases once development begins. Reserve
new author-selected questions for any subsequent transfer estimate. This
small sample supports keeping learning opt-in.

## Audit and replay

Both repeats agreed on route, dispatch, output values or stop, and verdict.
Across all 38 executions the harness observed zero model calls, network
connections, unapproved dispatches or excess stages. Scored attempts took
4.26 seconds in aggregate with zero rounds and 7.72 seconds with two rounds.
Timing excludes interpreter startup and offline packet translation. It
includes planning and local approval for executable cases. Costs differ with
the work completed. No remote calculations ran.

* [32 scored runs](results/trials.csv) and [their raw records](results/trials.jsonl)
* [Six method controls](results/controls.csv) and [their raw records](results/controls.jsonl)
* [Runner](run.py) and [independent scorer](score.py)

Use the [replay instructions](protocol.md) with a fresh local output folder
and the recorded implementation. The earlier synthetic fixtures and this
exercise share input contracts. The public rows test unfamiliar records and
alternative wording. They provide limited evidence about end-to-end work
from raw files, model-assisted planning, or performance across whole fields.

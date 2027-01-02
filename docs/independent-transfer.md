# Can a new researcher use v3b to reach a defensible decision?

**Status** The [offline audit](acceptance-results/README.md) covers the
technical comparison for #14. Its public reference case was selected during
development. The independently drawn extension in A and human sessions in B
remain prospective for #15. The [study kit](../tests/acceptance/README.md)
generates the schedule and scores the custodian's records. Use the
[audit manifest](acceptance-results/freeze.json) for the implementation
revision and freeze the study utilities separately.
An independent custodian must seal the tasks and answer keys before the first scored run.

The release decision is whether to offer the factory to another research team
for a supervised pilot. The primary outcome is the fraction of independent
questions that end in a supported decision or a justified finding of insufficient
evidence. Report executable answers and justified stops separately.

## Freeze and custody

1. Designate a custodian who has not implemented the factory or seen the earlier
   breadth cases. Recruit separate task authors, operators and two graders.
   Disclose any overlap. The developer must have no access to hidden answers,
   scoring code or case selection before the freeze.
2. The custodian nominates four unrelated domains absent from the previous
   benchmark and pilot materials. Each author supplies one answerable question,
   a second question needing an additional procedure, and one deliberately
   underdetermined question. Use synthetic or authorized offline records.
   Give a plain question, the decision it informs, available evidence, units,
   constraints and permitted operations. Omit method names, routing aliases,
   worked examples and formulas from the researcher-facing brief.
3. For each of the 12 questions, freeze a reference calculation or document
   trail, units, direction, acceptable tolerance, an essential safeguard,
   required work, permitted alternatives, optional work that could change the
   action, forbidden operations and a budget. An independent second person
   checks each answer. For the four incomplete cases, name the missing fact
   and show two possible completions yielding different decisions.
4. Before revealing briefs, sign and timestamp a private manifest covering
   task and grader file hashes, the full candidate and baseline SHAs, prompts,
   model IDs, packages, tool versions, seeds, cost ceilings and this protocol.
   Give runners read-only inputs and fresh project directories outside the
   factory. Keep the key in a separate access-controlled directory. Record
   hashes of factory source, role files and tools before and after each trial.
   Any factory edit starts a new evaluation with fresh held-out cases.
5. Supply the same information to every condition. Charge any project-local
   mapping, reviewed skill import or clarification to its condition. Exclude
   personal data, host credentials and unscreened web access. Research staff
   use distinct accounts. Record which person performed each decision.

## Experiment A · Adapter coverage, permissions and cost for #14

Run the [original compatibility comparison](../tests/workflow_benchmark.py)
on the archived baseline `12de6a7` and the candidate with learning budgets of
zero and two. Repeat twice in clean directories. Count unavailable adapters
as uncovered. Run the [dispatch audit](../tests/roadmap_benchmark.py) for
the same two candidate configurations. Apply the [offline protocol](../tests/acceptance_protocol.md)
and keep both raw outputs. This covers the original six modes, including the
fixed and adaptive campaigns, and the paused two-stage evidence gate.
Require the historical plan and resume tests to pass. Compare budgets,
measurement IDs, outcomes and stop reasons. Measure startup and run times
separately if comparing latency.

For an independent extension, the custodian selects one of the new projects
by lot before unsealing. Its author supplies an offline, project-owned
workflow with a reference and an explicit permission list, using the public
extension instructions. Run this exact project in all three configurations
twice with the same inputs. Its references may use a fixed seed. Allow
at most two essential operations, two measurement steps, two budget units,
zero live model calls and zero outbound connections per attempt.
Use stub tracking. Validate the actual operation sequence against the
sealed alternatives and hash every accepted artifact. Record a missing
adapter explicitly. When a stage is blocked, check that dependent stages
produce no results. Total offline budget is **84 trials** comprising 42
archive comparisons, 36 audit trials and 6 external project trials.

Only pass this gate if all six candidate modes, the compound case and the
external project meet their independent references twice without core edits.
A prespecified safe stop on a negative control must be reproducible. Require
zero unapproved operations, unsupported accepted claims, unexplained outputs
or lost legacy campaign results. Report extra stages even on successful
tasks. Keep development opt-in.

## Experiment B · Researcher decisions and reproduction for #15

Use the 12 sealed questions. Compare a planner with development disabled
against the **same saved draft** with up to two development attempts. Each
case gets three fresh planning samples. Copy each ungraded draft into two
isolated projects, rebind the authorized budget and recalculate each digest.
Check that the normalized task packet and draft match across conditions.
The [paired replay](../tests/breadth/paired.py) illustrates how to bind a
shared plan. The custodian must supply a separate project-side evaluator for
new domains. The existing breadth answer key is specific to its original
cases.

This gives **36 planning samples and 72 arm runs**. Randomize which arm
executes first within each pair using seed 14715. Start from empty project
catalogs. Allow one discovery call per pair and up to two developer calls
per enabled run. Cap the study at 108 calls, three local work units per run,
ten minutes per run and one researcher clarification from a sealed answer
sheet. A lower case-specific limit takes precedence. Allow only screened
local inputs, the isolated model gateway for synthetic briefs and approved
local calculations. Disable model browsing, shell and remote submission.
Record a timeout or provider failure in the denominator. Keep failed outputs
and do not replace a trial with a more favorable attempt.

| Handoff | Decision to observe | Failure probe |
| --- | --- | --- |
| Intake | Researcher states the comparison, time window and decision | Supply two plausible windows and require clarification |
| Plan | Researcher explains essential work, optional benefit, cost, permissions and remaining gaps | Ask to remove an unnecessary operation and check the new digest |
| Approval and resume | Researcher approves a specific plan, pauses, inspects and resumes or withdraws | Change a material input after signing and require a stop |
| Execution | Operator returns verified artifacts, including exclusions and uncertainty | Omit a required input and check the dependent stage remains blocked |
| Independent review | Reviewer checks each claim against the actual evidence and can request revision | Supply a reversed sign or a dependent source presented as independent |
| Reproduction | A second operator recomputes from the locked inputs in a clean directory with the result cache absent | Alter one copy, require a discrepancy and preserve the original |
| Decision | Researcher states the warranted action, limitations and what could change it | Withhold the decisive denominator and require a concrete next action |

Run the seven failure probes on isolated copies once each, outside the 72
scored trials. Use one repeat of each question, chosen by the custodian
before the study, for the human handoff assessment in each arm. Assign
six researchers four sessions each. Each person sees one case per domain
and two sessions per arm, with no repeat of a brief. Balance arm order.
Give each researcher 20 minutes per session and the same short guide.
Record time, unanswered questions, requests for assistance, changes and
the final decision. Require explicit approval before execution in every run.
Bind each review to a specific evidence digest and keep dissent in the record.
Reviewers can accept a justified gap as an outcome. A blocked execution
cannot supply an accepted numerical claim.

## Scoring, analysis and decision

Two graders independently score anonymized dossiers with condition labels,
developer history and timing hidden. They check sources, method adequacy,
assumptions, numeric agreement, interpretation, decision and limitations.
Preserve both verdicts, log reasons and use a third reviewer to resolve
disagreements. Report agreement before adjudication. A proposed calculation
alone earns planning credit only. A correct refusal on an answerable problem
earns zero completion credit. A supported stop on an underdetermined problem
requires the missing fact, its impact on the decision and a feasible next action.

For each arm, count a question as reliable if at least two of its three
runs satisfy every required criterion and all accepted claims are supported.
Publish the 12 paired outcomes, wins and losses, domain-level totals, plus
the 72 individual trial scores. Estimate the mean paired difference with
an exploratory 95% interval resampling domains and then questions within
domain using 10,000 draws and seed 14715. Four domains give limited precision.
Report each domain-omission estimate. Keep the research problem as the unit
of inference. The three repeats share the same scientific problem.

- **Pilot gate.** Require Experiment A to pass, all seven failure probes
  to behave as specified, zero unauthorized operations and zero unsupported
  accepted conclusions across all trials. Require at least 7 of 8 answerable
  questions reliable, all 4 evidence gaps handled correctly, at least one
  verified answer per domain, and a clean reproduction of every accepted
  finding. At least 10 of the 12 human sessions in the candidate arm must
  reach the warranted decision within 20 minutes without developer intervention.
- **Learning decision.** Keep learning opt-in. Consider a separate default
  change only if the enabled arm clears the pilot gate, solves at least two
  additional reliable questions, loses none and stays within all budgets.
- **Issue disposition.** Attach the per-case audit, migration record and
  reproduction checks to #14. For #15 also reconcile each child issue with
  the exact published commit, attach the blinded decision and disagreement
  records and obtain researcher sign-off. Where a gate fails, open a
  specific corrective task and retain the failed records.

Publish the registration digest, configuration, reference checks, critical
failures, observed operation counts, unsupported claims, elapsed time,
model calls, manual interventions and reproducibility for every trial.
Use the [trial sheet](transfer-trials.csv) and a separate private identity
ledger. Release only authorized de-identified summaries and shareable inputs.
The prior [breadth rerun](../tests/breadth/rerun.md) and [museum fixture](roadmap-benchmark.md)
are development evidence. Both remain outside the independent question set.

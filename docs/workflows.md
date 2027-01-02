# Research workflows on v3b

Use `workflow` for project-owned, ordered research stages. Existing
`campaign` commands and approvals remain available. This guide covers the
supported procedures and their limits. Read the [benchmark](workflow-benchmark.md)
before interpreting the results.

## Try a complete local project

With an editable install, copy the fictional [transit project](../studies/transit-example/research.json)
to an unused directory outside the checkout. Its corpus contains one weekday
estimate and no weekend estimate. The second stage checks the weekday mean.

```powershell
Copy-Item -Recurse studies/transit-example ../transit-demo
Set-Location ../transit-demo
research-factory workflow tools
research-factory workflow plan
```

Inspect `plan.md` and `plan.json`, including the exact scope, files, skills, operations,
checks, cost and blockers. The CLI prints a digest. Plans and results live
under `runs/_workflows/<digest>/`. Choose whether to revise the project,
stop or approve that version. The following commands illustrate separate
decisions by an authorized reviewer using the plan and result digests.

```powershell
$key = Read-Host "Reviewed plan digest"
$reviewer = Read-Host "Independent reviewer name"
research-factory workflow approve --digest $key --reviewer $reviewer --note "Checked protocol, sources and permissions"
research-factory workflow run --digest $key --limit 1
research-factory workflow run --digest $key
Get-Content "runs/_workflows/$key/evidence.json"
Get-Content "runs/_workflows/$key/replication.json"
$evidence = Read-Host "Checked evidence_digest from the completed run"
research-factory workflow review --digest $key --evidence-digest $evidence --reviewer $reviewer --verdict accept --note "Checked"
```

Expect one direct cohort for weekday, insufficient evidence for weekend,
and a recomputed mean of 10. Read the numbered Markdown report and JSON
review history under `reviews/`. Use `revise` or `reject` to withhold
conclusions. A blocked run needs remediation. Reviewers can record their
objections even when a run is incomplete.

## Verify the review

For an acceptance, read the artifacts and use `--note "Checked"` with the
exact plan and evidence digests. The run returns a `findings` array. Save that
array as JSON and pass `--findings checked.json` to compare an independently
checked copy. The comparison covers the entire array, including the order of
comparisons, file digests, values, intervals, units and periods when supplied.
Omitting the file attests the values derived from the receipt-checked results.
v3b writes those values into the numbered JSON review. Keep the evidence digest
with the decision. For objections use `revise` or `reject` with an explanation.
Acceptance uses controlled acknowledgements. A prose conclusion in
an older acceptance command now requires revision to this format.

For paired rates, v3b subtracts the rate in the declared before window from
the rate in the after window. An interval spanning zero leaves direction
unresolved. When exposure
is absent, the report requests complete pairs. A descriptive comparison
cannot support a causal conclusion. Check the decision, scientific scope
and source interpretation separately.

## Start from a decision and local records

Supply the question, goal, constraints, permitted operations and project
files under neutral input keys. For example, supply readings with observations,
a target and a tolerance and ask whether the reported average is accurate.
`workflow plan` checks for a supported objective and one compatible local
JSON source. The plan names each owner, skill, operation, cost and check.
Review the proposed method and the exact files before approval.

For a conditional calculation, ask to verify the mean only if the reports
directly cover one specified comparison. Supply a separate record collection
and numerical dataset. The coverage decision controls whether the numerical
tool runs. For eligibility questions with a single requested comparison, set
`examples` to the independently labelled file described below. For a two-group
survey, supply the sampling design and group totals. With local development
enabled the planner can test a missing estimator against reference cases.
Each new method requires project approval. A zero development budget still
allows previously approved skills that pass the current checks.

The offline planner recognizes a bounded set of English objectives and
typed local files. Ambiguous bindings, missing designs and unsupported
dependencies require clarification. Explicit stages and reviewed plans
retain their original bindings. The [decision tests](../tests/test_plain_questions.py)
illustrate the supported scope.

The [local transfer results](question-transfer.md) compare both development
budgets and document when v3b stopped for missing evidence.

### When two methods or inputs could fit

The local planner checks what should be compared and the structure of the
available records together. For example, a question about the difference in
offers per hundred applicants needs separate denominators for both groups.
The plan states the subtraction order and the population weighting. A change
in events relative to exposure across matched periods instead calls for
complete pairs. A pooled comparison weights those periods differently.
Inspect the proposed units, windows and weighting before approval.

When two extracts could support a reference check, give each a short,
non-sensitive `source_version` such as “full year” or “summer months”.
The planner can present those choices in a clarification. Select the intended
extract in `inputs` or bind it in an explicit stage, then regenerate and
approve the revised plan. A file's shape alone can suggest a question.
Execution always requires a reviewed plan and the appropriate permissions.

See the [before and after replay](../tests/public_decisions/comparison.md)
for the wording test and examples of decisions that still require input.

## Migrate an existing study

From the factory checkout, import the fictional injury request into a new
local directory. Use a private working directory for any real study.

```powershell
research-factory workflow init --project-dir ../review-demo --request studies/maturity-injury/request.json --author Analyst
```

This creates `research.json` without publishing anything. Existing request
files, charter projects, advisor profiles and agent snapshots are unchanged.
For an existing research repository, point `--project-dir` at its root.
Keep definitions, approved scripts, protocol and data there. Ignore `plans/`,
`runs/`, confidential inputs and generated outputs in version control.
The [pilot CSV](../studies/maturity-injury/README.md) remains usable with its
existing script. For the new evidence mode supply a JSON corpus plus verified
extractions. Leave any comparison without a verified estimate unresolved.

1. Set the question, goal, author, protocol (`exploratory` or `confirmatory`),
   revision, constraints and hypotheses. Reference project-local files in
   `references` and `approved_code`. Resolve the scaffold's `decisions_needed`
   and record the decisions in the protocol. A nonempty list blocks approval.
2. Prefer [typed requirements or a draft blueprint](capabilities.md).
   For simple legacy prompts, supply `inputs` as a mapping from mode to source file.
   The offline router matches explicit terms in the question and goal.
   Ambiguous or unmatched requests require explicit `stages`. For example,
   `"inputs": {"simulation": "power.json"}` can answer a simulation request.
3. For model-assisted planning on permitted, unrestricted text, explicitly
   enable `model` and `network` and run `workflow map --rounds 2`. This sends
   the question, context, reference text and constraints to the configured
   model. Inspect the resulting `project.md`. Point `plan` at the corresponding
   relative `project.json` to bind its reviewed essential steps. A single
   exact method ID or legacy evidence alias can bind a unique input.
   Otherwise use typed requirements from discovery or supply each
   stage's one-based `route_steps`. Every essential step must have one owner
   and follow its prerequisites. Check the semantic fit yourself.
4. For composition, give each stage a distinct `mode`, a project-relative
   `source` and optional `after` list of earlier modes. Use `requires_direct`
   after evidence to gate work on a named comparison. Later stages have
   separate typed inputs. The runner does not synthesize missing raw data.
   An optional stage must state a `reason`. Omit it to defer the expense.
   Each stage costs one budget unit by default. Reserve at least one per
   authorized campaign measurement. Set `required_skills` to versioned IDs
   such as `evidence_synthesis@1` to require a particular procedure.
5. Grant only the necessary operations in `allow`. The default is empty.
   `restricted: true` excludes network, remote and model operations. The
   workflow checks permissions during compilation and dispatch. Existing
   standalone campaign commands have their own separate authorization rules.

## Procedure contracts

- **estimation** uses `statistics`. It handles two-group stratified binary
  shares and totals. See [development and verification](capabilities.md).
  The separate discrimination procedure produces a protocol only.

- **fixed and adaptive** use a schema 2 charter as the source. Allow
  `campaign` and `tracking`. The [charter](campaign_charters.md) needs its
  own approval. External tracking requires network permission. Codex needs
  model and network permission. SSH requires `remote`, `network` and a
  project-relative stage `target` matching the [approved profile](ssh-campaigns.md).
  The adapter preserves existing ledger and stop behavior.
- **evidence** uses `screen`. Follow the [sample corpus](../studies/transit-example/corpus.json).
  Supply optional uncertainty or null. Only verified extractions linked to
  admitted document URLs count. Cohorts are deduplicated per comparison.
  An optional inline historical `policy` and `queries` use the existing
  [dated screening rules](historical-literature.md). The supplied extractions
  and overlap assignments require human verification. No pooled effect is inferred.
- **observational** uses `statistics`. Supply `before`, `after`, `exposure_unit`,
  `comparisons`, `confounders` and `rows`. Each row has a string `unit`,
  `comparison`, `period` (before or after), `events` and `exposure`. Null
  values or zero exposure exclude that unit for that comparison. Aggregate
  repeated records within period, then calculate an equally weighted mean
  of after-minus-before rates, a paired t interval and leave-one-out range.
  At least two complete independent units are needed. This descriptive
  calculation does not adjust for confounding or support causal conclusions.
- **simulation** uses `statistics`. Example input is
  `{"effects":[0,0.5],"seed":42,"sample_size":100,"replicates":10000,"precision":0.005}`.
  Simulate a two-sided z test under normal sampling with known unit SD.
  The default alpha is 0.05. Stop per scenario at the replicate cap or
  when the worst-case Monte Carlo standard error reaches the precision target.
  Checkpoints preserve independent batch seeds and simulated labels.
- **replication** uses `statistics`. Supply an arithmetic mean `target`,
  an absolute `tolerance` and authorized numeric `observations`. See the
  [example](../studies/transit-example/reference.json). The runner recomputes
  in a fresh temporary directory. Missing observations block the comparison.

## Project-local learning

The existing [planner](research_planner.md) proposes advisory profiles.
The workflow can also learn a bounded categorical eligibility rule. Set
`examples` to a JSON file, `skill_rounds` to 1–4 and the evidence stage's
`comparison_filter` to the affected comparison. Each extraction should
provide a string-valued `attributes` mapping. Example labels follow.

```json
{
  "purpose": "Include weekday estimates only",
  "fields": ["day"],
  "training": [
    {"attributes": {"day": "weekday", "site": "A"}, "eligible": true},
    {"attributes": {"day": "weekend", "site": "A"}, "eligible": false}
  ],
  "validation": [
    {"attributes": {"day": "weekday", "site": "B"}, "eligible": true},
    {"attributes": {"day": "weekend", "site": "B"}, "eligible": false}
  ]
}
```

The learner first checks approved local rules. It can combine categorical
conditions in the declared field order. A field can admit up to eight
observed positive categories. Missing fields and unseen categories fail the
filter. Candidate selection uses training records alone.
It stops after the first independent validation failure or the round limit.
A rule may exclude rows only. Use non-sensitive categories, separate groups
and independently labelled counterexamples. Review the proposed rule and
failed attempts before approving. Only approved rules enter
`plans/_skills/eligibility/`. No code, tools or privileges are generated.

## Trust and recovery

This is a trusted local workspace. Reviewer names are recorded attestations.
Distinct names are enforced, but the CLI cannot authenticate two people.
Use separate access controls and independent scientific review. Local
measurement scripts are trusted code with the host's access. Review code
and isolate sensitive data before use. Never put secrets or identifiable
records in manifests, labels, notes, source URLs or prompts.

The plan digest covers the project revision, input hashes, stage definitions,
agent lock, Python source, tool versions and environment. Material changes
require a new plan and approval. Keep confirmatory amendments in a new
revision with a written reason. Mark subsequent exploration separately.
Rerun an unchanged workflow to skip verified stages. Receipts detect
accidental changes, but a writer with control of the project can change
local records. If an active lock remains after a crash, reconcile prior
effects and the campaign ledger before manually recovering the workspace.
A report is evidence of a review, never automatic proof of scientific validity.

## Extension points

- Add a versioned method with prerequisites, purpose, inputs, outputs, owner
  and failure check in [methods.py](../src/research_factory/methods.py).
  Keep compatibility aliases for historical locks. Promote a project rule
  only after cross-project tests and explicit code review.
- Add a tool contract and permission-checked handler in
  [workflow_tools.py](../src/research_factory/workflow_tools.py). R and Git
  discovery alone confers no execution authority. Test denial and permitted use.
- Add a typed input and bounded calculation in
  [workflow_science.py](../src/research_factory/workflow_science.py) and
  route terms in [research_project.py](../src/research_factory/research_project.py).
  Compose existing operations in the manifest whenever possible.
- Add an independent role only for a new decision responsibility. Define
  its contracts, version its Markdown and test the lock and review path.

# Research agent roles

The Markdown files in `agents/` define reusable research roles. Each definition
declares a model, reasoning effort, and versioned input and output contracts in
YAML front matter. The body supplies the role instructions. The factory ships
these files with the CLI and validates the input and response in Python.

| Role | Contract | Entry point |
| --- | --- | --- |
| Research intake | Request → research brief | First stage of `campaign design` |
| Experimental designer | Brief and available methods → draft design | Second stage of `campaign design` |
| Plan reviewer | Brief and draft design → scientific review | Third stage of `campaign design` |
| Forecast reviewer | Proposed grid and released observations → per-sample decisions | `forecast review` |
| Measurement integrator | Reference materials → script and assumptions | `measurement draft` |
| Results analyst | Evidence snapshot → cited findings and uncertainties | First stage of `campaign propose` |
| Next experiment proposer | Evidence and analysis → proposed test, question, or stop recommendation | Second stage of `campaign propose` |
| Project summarizer | Recorded experiment reports and tables → project narrative and figure specifications | `project summarize` |

Edit `model` and `reasoning_effort` in the individual role file to configure
that role. An editable installation picks up edits directly. Rebuild a wheel to
include changes in a packaged installation. Increase the role version when
changing its instructions or model settings. Designs, proposals, and successful
measurement drafts record the role hash and requested settings. The design and
proposal workflows save a rejected record if a model call fails.

## Design an initial experiment

From the problem directory, pass a Markdown, text, or JSON request to the
planning agents. A JSON request has three fields. Set `question` and `context`
to strings and `constraints` to an array of strings. You can also pass a question
directly with `--question`.

```powershell
research-factory campaign design --request requests/request.md
```

When you have known methods or a fixed budget, provide them on the command
line. Repeat `--method` to list the available methods.

```powershell
research-factory campaign design --question "Which search finds a better result with the same trial budget?" --method "uniform grid" --method "random sampling" --max-measurements 12
```

The CLI saves the input, brief, draft design, reviewer findings, and model
records under `plans/_designs/<design-id>/design.json`. Review the design,
answer any open questions, and use it to prepare a schema 2 charter. Approval
and measurement execution use the charter commands.

Add `--max-iterations 3` to allow up to three designer and reviewer passes,
including the first. When the review requests revisions, the next pass gives
the designer the full review and the previous draft. The loop stops when the
reviewer accepts a draft, identifies a question that needs the researcher, or
reaches the limit. The design record keeps the draft and review from every
pass. The iteration limit governs planning calls and uses zero measurements.

| Exit code | Result |
| --- | --- |
| 0 | Draft ready for your review |
| 2 | Reviewer requested changes or intake left questions to clarify |
| 1 | Invalid request, rejected design, or model call failure |

## Run a proposal checkpoint

From the factory checkout, try the synthetic paired example.

```powershell
research-factory campaign propose --evidence docs/examples/missing-pair-evidence.json
```

The fixture has two complete matched pairs, one missing arm, and just enough
budget to complete the missing pair. The replay saves its snapshot and proposal
under `runs/_proposals/` by default. Use `--output-dir` to choose a location.
Open `proposal.md` in the output directory to read the analysis, next step, and
any design review in one place. The CLI prints its path alongside the JSON record.

In a problem repo, analyze a current schema 2 charter.

```powershell
research-factory campaign propose --charter campaigns/charter.json --project-dir .
```

Supply `--actions experiments/candidates.json` when there are concrete
comparisons to consider. The file is an array of entries with `id`,
`description`, `measurement_cost` (a positive integer), and `parameters`
(an object with fixed values such as method name and matched seed). See
the [paired fixture](examples/missing-pair-evidence.json) for sample entries.
Without a catalog, the agent can ask a question or recommend stopping.
Campaign proposals are saved under `runs/_campaigns/<charter-id>/proposals/`.
Pass a saved `evidence.json` to `--evidence` to compare role settings on the
same snapshot.

For a separate follow-up to a finished campaign, set a prospective planning
budget with `--follow-up-budget` and use `--max-iterations 3` to enable
collaboration among the proposer, designer, and reviewer. An analyst first
summarizes the parent evidence. Each planning pass proposes a candidate,
drafts the experiment, and reviews the draft. If the review requests changes,
the next pass receives the previous proposal, design, and review. Ready
designs, requests for clarification, and exhausted budgets end the loop.
The new measurement budget describes a proposal for researcher approval.

When a proposal would use the last available measurement (one remaining,
cost one), v3 automatically drafts and reviews the design, with one revision
available by default. Set `--max-iterations` to choose a different pass limit.
These planning calls do not consume measurements. The reviewer compares the
test with the strongest feasible alternative against the original question.
The same check applies to reviewed designs that exhaust a larger budget and
to a newly drafted final follow-up job. A zero-cost replay does not consume
the last job. No review authorizes execution.


Use `--open-proposals` to request a method beyond the candidate list. Such
a proposal must cite evidence and state a concrete method and measurement
cost. Use zero new measurements for retrospective work on recorded evidence.
It goes through the same planning and review flow. If a proposal was rejected
after its analyst and proposer responses were saved, pass
`--resume-from <proposal.json>` with the original evidence and proposal mode
to reuse those responses and continue into design and review. GP campaign
evidence includes the initial policy and the predictions and observed errors
recorded at each GP step.

The factory checks evidence citations, candidate IDs, declared measurement
costs, and snapshot freshness. Each attempt records the analysis and decision
along with role settings and raw responses. An `ask` or `stop` is advice for
the researcher. The proposal command spends zero measurement budget. The
schema 2 runner and its existing approval process handle actual measurements.
It remains possible to use Gaussian process expected improvement for the
individual points between proposal checkpoints.

The model calls require the authenticated Codex CLI and send the supplied
evidence or reference contents to the configured model. The CLI runs from a
temporary directory with shell and web search disabled. For a blind
evaluation, keep the simulator formula out of the supplied evidence.

### Review the calculations behind a finding

Follow-up collection checks the staged compute.py against the job fingerprint.
The final role packet includes this source text, its SHA-256 and the associated
measurement ID under `context.follow_up.analysis_script`. The repair path uses
the repaired job. This sends the script to the configured model roles with the
evidence. Keep credentials, identifying records and machine settings outside
measurement scripts. The data file itself stays outside this source attachment.
Replays can supply earlier programs in `context.analysis_scripts` with their
evidence IDs. The replay coordinator is responsible for verifying provenance.

The analyst compares requested quantities with reported outputs. The reviewer
checks failures, labels and consequential calculation steps. The proposer
weighs a focused correction against a new experiment. A source inspection can
explain why an output went missing. Numerical validation still requires an
approved run. A final review with no measurements left reports unresolved
items and preserves independently supported findings. When a design has
already used one pass of revisions, the workflow can still reject the record.

### When a revised analysis still fails review

With `--open-proposals` and at least one measurement left, two consecutive
`revise` verdicts can trigger the repair referee. The referee needs an
identifiable measurement, direct quotations from the revised analysis and
latest review, an isolated correction on the same inputs, an independent
check and a specific claim to withhold. The referee judges whether the two
quotations support the same defect. Code checks the quotations and evidence
references. Missing evidence or an inconclusive interpretation alone cannot
justify a repair.

A designer and plan reviewer must agree on a one-job diagnostic. With
`repair_only`, the CLI returns 2 and the analysis verdict stays `revise`.
Inspect `proposal.md` and the history in `proposal.json`. For follow-up
preparation, supply `--reviewed-design` with the adjacent `repair-design.json`
and the original input file. Verify its identity against the archive before
approval. Preparation checks the design and review against the proposal.
Execution requires separate approval. The follow-up receives the disputed
scope, and the new result requires fresh analysis and independent review.
A failed check leaves the affected claim unresolved.

## Define the scientific goal before design

Fill in the generated `[scientific_goal]` section of the problem's
`research-factory.toml` before asking v3 to design experiments. State the
quantity or claim, population, reference or denominator where relevant,
unit, and the evidence needed to answer the question. Use the request for
the hypothesis and constraints. The charter objective guides which measurement
to try next. The scientific criterion governs what the study can conclude.

For example, estimate a time without imposing a pass/fail test.

```toml
[scientific_goal]
target = "Time to onset under each protocol across all production batches"
unit = "s"
criterion = "Evaluate absolute error on withheld batches and report uncertainty."
lower = 0
```

Both range limits are optional. A bounded response can still be a continuous
estimate. Include a decision table only if the question calls for a decision.
Give the scientific or practical reason for the rule. For example, add the
following to the time study if the question is which protocol is fastest.

```toml
[scientific_goal.decision]
kind = "compare"
alternatives = ["b", "c", "d"]
direction = "minimize"
tolerance = 0.1
rationale = "The timer resolves differences larger than 0.1 seconds."
```

Each alternative names a grid ID. V3 compares all declared IDs, using a
released observation where available and the forecast elsewhere. Choose
`minimize` or `maximize`. A tie within the declared tolerance gives a
`null` winner. For an alternative question about an instrument deadline,
replace the comparison table with this one.

```toml
[scientific_goal.decision]
kind = "threshold"
boundary = 12
tie = "unresolved"
rationale = "The sampling window closes at 12 seconds."
min_conditions = 2
```

For a threshold, choose `above`, `below` or `unresolved` for values
on the boundary or within the optional absolute tolerance. Both decision
types default to zero tolerance. The optional `min_conditions` sets the
number of distinct cited conditions in each pending target's own group
needed for an effective decision. Give replicates the same condition label.
A reviewer can adopt an improved estimate while leaving the decision
unresolved. A count alone cannot establish independence or significance.

The intake, designer and reviewer receive the goal as a constraint. Campaign
analysis and follow-up planning receive the same definition in the evidence
context. Campaign approval fingerprints the configuration. Changing it
requires renewed approval. Existing projects can add this section before a
new study. Archived projects without the section retain their earlier workflow.

## Review a forecast revision

Before revealing measurements, save the original predictions as `grid.json`.
Assign comparison groups and condition labels before seeing the residuals.

```json
{
  "rows": [
    {"id": "a", "group": "timer-1", "condition": "reference", "original": 10},
    {"id": "b", "group": "timer-1", "condition": "slow ramp", "original": 8},
    {"id": "c", "group": "timer-1", "condition": "fast ramp", "original": 9},
    {"id": "d", "group": "timer-1", "condition": "pulse", "original": 11}
  ]
}
```

Run from the problem root. The start record fixes the experiment ID, goal
and original predictions in `runs/forecasts/onset/start.json`. Preserve a
copy or commit its digest before unblinding if independent verification
of timing is required. The local snapshot checks consistency across rounds.

```powershell
research-factory forecast start --study onset --grid grid.json
```

After releasing the reference result, supply only the new observation,
one proposal per remaining ID and the scientific rationale in `update.json`.

```json
{
  "measurement_id": "a",
  "observed": 15,
  "proposed": {"b": 16, "c": 13, "d": 12},
  "rationale": "The reference was five seconds late. Check how much of the apparent timing offset transfers to each protocol."
}
```

```powershell
research-factory forecast review --study onset --round 1 --packet update.json
```

Review each update before revealing the next observation. Increment
`--round` for the next release. V3 reconstructs the original and last
effective forecasts, checks prior reviews locally and rejects changes to the
goal, grid or released history. To investigate a revised definition, use a
new study name and disclose any measurements already seen.

The reviewer compares each proposal with the original, previous value and
a simple correction based on the mean observed minus original residual in
its group, clipped to any supplied bounds. The reviewer receives only the
released packet and calculations, with web search disabled. Keep future data
and answer keys out of free text. Each adoption of a changed number needs
the newest measurement and relevant same-group evidence.

Use the `effective` values in `round-0001/review.json` for the next step.
`conclusions` records the previous, proposed and effective forecast decisions.
For pure estimation this object is empty. These labels describe predictions.
The analyst must still evaluate the study's evidence criterion and uncertainty.
Repeat an identical round to reuse its checked review. Each round requires
at least one pending forecast.

Historical v1 packets remain readable via `forecast review --packet old.json
--output-dir old-review` outside configured studies. They retain the original
boundary, tie convention and two-condition crossing guard for replay.

## Summarize a project and generate figures

Run the summarizer from the problem repository or point it to the problem
folder in a multi-root workspace.

```powershell
research-factory project summarize --project-dir .
research-factory project summarize --project-dir . --focus "When does structure improve optimization?"
```

The role reads the project's README, Markdown under `experiments/`, saved
campaign reports and summary JSON, and legacy run reports. It can plot CSVs
under `experiments/`, campaign summary folders, and legacy run results. To
include a table available only in MLflow, export it to
`experiments/figure-data/` before invoking the command. The saved evidence
catalog lists which sources and columns the role saw. It uses local files, so
the MLflow server can be stopped.

Each invocation writes a timestamped folder under
`runs/_project_summaries/`. Use `--output-dir` to choose a different parent
folder. The folder contains an evidence-linked `summary.md`, the source
catalog in `evidence.json`, and the role and figure specifications in
`summary.json`. Figures are exported as PNG and PDF. The report gives the
source and instructions for each figure and lists any additional data
needed for plots it could not generate.

The renderer supports line, bar, and scatter plots. It can group comparisons
and average within a specified unit, such as a synthetic library, to weight
units equally. Optional intervals describe uncertainty across those units.
Use an archived contrast column for matched effects. The role receives
excerpts and column previews, and the renderer reads the CSV data locally.
Calling the role uses the authenticated Codex CLI. The command spends zero
measurement budget and saves its outputs to disk.

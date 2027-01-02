# Agentic Research Factory · v3b

**The goal of v3b is to help a researcher decide how to investigate an
unfamiliar problem and carry approved work through to a defensible answer.**
Start with the question, the decision it should inform, available evidence
and constraints. The factory should identify essential steps, explain when
optional work would help, select or develop suitable methods, and show what
the evidence supports. Identifying why a question remains unanswered is a
valid outcome.

One factory should serve independent projects across disciplines. A materials
search might need another measurement. An injury review might need to check
whether two papers describe the same cohort before counting the evidence.
Those decisions call for different workflows within the same system.

The [acceptance guide](docs/roadmap-acceptance.md) covers protocol amendments,
procedure registration, withdrawal and review. The [benchmark results](docs/roadmap-benchmark.md)
include reference checks, operating limits and repeat timings.

In the [ten-case offline audit](docs/acceptance-results/README.md), v3b
verified nine cases with learning disabled and all ten with two rounds.
The additional case required a project-local eligibility rule. Learning
remains opt-in. The [independent evaluation](docs/independent-transfer.md)
specifies who selects the unseen projects, what constitutes a supported
decision and how a second researcher can challenge and reproduce it.

## What works today

- **Plan research.** Use `research-factory campaign plan --request requests/request.md`
  from a project. Add `--skill-rounds 3` to map the work before selecting
  advisors, propose missing procedures and review coverage of essential steps.
  The default uses the fixed catalog unless the project enables skill rounds.
- **Review a design.** Use `campaign design --plan-skills` to run planning
  and pass advice into intake, design and independent review. A ready plan
  describes checks to perform. It grants no execution authority.
- **Run approved measurements.** Schema 2 campaigns support fixed schedules
  and adaptive decisions, with a local evidence ledger and MLflow tracking.
  The researcher must prepare and approve a charter before execution.

- **Compose research workflows.** Use `research-factory workflow plan`
  in a project with `research.json`. The new runner supports nine bounded
  modes, independent review records and approval tied to the plan digest.
  Start with the [offline example and migration guide](docs/workflows.md).
  The [benchmark](docs/workflow-benchmark.md) measures execution on small
  fixtures. Broader scientific transfer still needs validation.
- **Develop and verify procedures.** `workflow discover` drafts typed
  requirements and competing experimental predictions. The
  [capability guide](docs/capabilities.md) explains how to develop a
  bounded numerical procedure, independently check its results and
  reuse it in another project after review. The [breadth benchmark](tests/breadth/README.md)
  measures method selection, execution, scope and transfer separately.

See the [research overview](docs/agentic-research-factory-overview.md),
[four-layer architecture](docs/architecture.md) and
[v3b roadmap and release criteria](RESEARCH_SYSTEM_ROADMAP.md).

## Start with a question

Install the checkout in its own Python environment. From the factory root,
try the [injury review example](studies/maturity-injury/README.md) with a
budget of zero measurements. This invokes model roles and writes a plan.

```powershell
python -m pip install -e .
research-factory campaign plan `
  --request studies/maturity-injury/request.json `
  --project-dir studies/maturity-injury `
  --goal "Identify which comparisons the evidence can answer and what is missing" `
  --max-measurements 0 --skill-rounds 3
```

Read `project.md` in the resulting design directory to see the proposed
steps, unresolved checks and next action. The [planner guide](docs/research_planner.md)
explains the review outcomes, model call limits and project-local skills.

## Start a measurement project

For a project that needs measurements, scaffold a separate repository.
Set `$researchWorkspace` to the parent directory for the project first.

```powershell
research-factory init-problem P3 `
  --visibility private `
  --parent-dir $researchWorkspace `
  --factory-dir .
```

The new repository contains a version pinned `research-factory.toml`, a
`measurement.py` stub, and a generic schema 2 draft charter. Before design, define the outcome, unit and evidence criterion in
`[scientific_goal]`. Add a threshold or comparison only if the question needs
one. See [scientific goals and forecast updates](docs/research_roles.md#define-the-scientific-goal-before-design).
Implement and check the measurement operation before approval. See [creating a problem](docs/creating_problem.md).

`init-problem` also creates and pushes a matching public repository on
GitHub and configures experiment issues. Use `--visibility private` for a
private repository or `--local-only` to skip GitHub setup.

Ask the intake, designer, and reviewer roles to draft the scientific design
from a research request. Use the resulting design to prepare the charter.

```powershell
research-factory campaign design --request requests/request.md
```

For a historical test, place `literature-policy.json` at the problem root.
V3 screens a dated collection before the first design agent runs and saves
each eligible and excluded source in a private ledger. See
[historical literature screening](docs/historical-literature.md) for the
offline check, cutoff rules and audit format.

Codex can draft that script from project-local directions and code:

```powershell
research-factory measurement draft --instructions protocol.md --reference reference.py
```

This creates a reviewable draft and does not run a measurement.

For a study that chooses which measurement comes next, declare its success metric and budget
for [goal-aware selection with a frozen comparison](docs/selection_studies.md).

### Verifying a design within a fixed budget

The adaptive planner records a control, two predicted outcomes, the expected
number of informative cases and what would change its conclusion before each
measurement. An ablation can be a registered design. For fresh comparisons,
set `confirmation`, `panel_units` and `unit_name` on `AdaptiveStudy`. Reserve a
development panel independent of screening and final testing. Group related
observations into one independent unit when appropriate.

The planner can choose `verify 1 0` to compare the designs measured at steps
1 and 0. Verification spends one round and uses the panel once. The callback
receives `(step, candidate_id, control_id)`. Return a
`research_factory.verification.PairedCheck(candidate_id, control_id, losses)`
with one (candidate loss, control loss) pair per unit. The next decision sees
the signed difference, its standard error and counts of changed, improved and
worsened units. A fresh comparison informs the conclusion and stays outside
the registered screening ranking.

### Reviewing predictions after each fit

The adaptive planner declares numeric conditions before measuring. The factory
checks each one and records the chosen fit separately from the scientific
conclusion. See [condition checks and examples](docs/condition_audit.md).

## Run a campaign

From a problem repository:

```powershell
research-factory campaign validate --charter campaigns/charter.json
research-factory campaign status --charter campaigns/charter.json
research-factory campaign approve --charter campaigns/charter.json
research-factory campaign run --charter campaigns/charter.json --max-steps 1
```

Approval binds the exact charter, measurement code, config, and initial CSV.
The runner measures one point per step and logs its decision, request,
response, result, and MLflow run. `--max-steps` bounds one invocation;
the charter bounds the whole campaign. P0 and P1 have separate draft generic
charters in their own repositories. They have not been approved or run.

The decision policy can follow a fixed schedule, use seeded random search,
maximize Gaussian process expected improvement, or request a structured
decision from Codex. A project's
measurement script defines how to evaluate each point. The
[charter guide](docs/campaign_charters.md) explains the policy options
and evidence records.

To compare the random and GP policies on a deterministic problem with a known
optimum, run the local benchmark from the factory checkout:

```powershell
.\.venv\Scripts\research-factory.exe benchmark --steps 20 --seeds 1 2 3 4 5
```

It reports final simple regret and target-hit rate without running a measurement
script or writing to MLflow. See [benchmarking](docs/benchmarking.md) to compare
reports across factory revisions.

### Locking agents across rounds

`AdaptiveStudy.run` pins the registered role files, model settings, input and output schemas, and role runner before the first measurement. It checks the requested role before each standard model invocation. The returned `agent_calls` hashes let you compare the definitions, evidence, assembled prompts, and validated responses across rounds. Custom decision callbacks are responsible for their own model calls.

For a campaign that spans processes, run `research-factory freeze-agents --output agents.lock.json` once before observing results. Pass `--agent-lock agents.lock.json` before the subcommand on every subsequent CLI invocation. In Python, wrap the campaign in `with locked_agents(Path("agents.lock.json")):` using `research_factory.model_roles.locked_agents`. Save the lock with the campaign. Reusing it checks the installed definitions again. The snapshot command refuses to overwrite an existing file.

Record the study's question, data access, coordinator code, review rules, budget and scoring procedure separately before the first measurement. The lock covers local role definitions and the invocation code. The coordinator still controls the protocol text and evidence supplied on each call. Provider model labels can also point to updated weights. For an independent evaluation, start a fresh history and reveal only the measurements allowed for that round. Test proposed rule changes in a separate campaign on problems held out from development.

## Research repositories

Keep each paper or benchmark in its own repository. Save the research question,
data provenance, scoring protocol, experiment code and findings with that project.
Pin the framework revision in the project configuration. The framework checkout
contains reusable agents, the CLI, documentation and software tests.

Use [the setup guide](docs/creating_problem.md) to start a study. Choose
`--visibility private` when working with unpublished studies.

Use `campaign propose` to ask a results analyst, a separate analysis reviewer,
and the next experiment proposer to recommend a scientific comparison. A
material review issue triggers one analyst revision; unresolved analysis stops
before a next step is proposed. It saves the evidence, review trail, rationale,
and role settings. See [analysis quality](docs/analysis-quality.md) for the
fixed-case check and [research agent roles](docs/research_roles.md) for commands
and a synthetic P1 example.

To summarize a problem's experiment history and generate figures from its
recorded results, run `research-factory project summarize` in the problem
repository. The command saves an evidence-linked Markdown report and figures
alongside the local run records. See [the project summarizer guide](docs/research_roles.md#summarize-a-project-and-generate-figures).

Each problem can publish an issue labeled `experiment` in its own GitHub
repository, with links to the recorded MLflow results. See the
[experiment tracking guide](docs/experiment_tracking.md) for setup and retries.

On a hosted installation, v3 sends coordinator metrics to the configured MLflow
server. Use `research-factory tracking study runs/my-study -- runs/my-study/audit.py`
for custom studies and `research-factory tracking sync` to verify saved studies.
See [hosted experiment tracking](docs/experiment_tracking.md#custom-study-completion).

For an installation without hosted settings, start the shared MLflow service once with `research-factory tracking serve`
before running P0, P1, or any newly scaffolded problem. Each problem gets
its own experiment in the shared UI at `http://127.0.0.1:5002`.

The older `plan`, `approve`, `run`, and `plugins` commands are retained for
historical exact-plan experiments. New problems should use schema 2 campaigns.
The [SSH campaign guide](docs/ssh-campaigns.md) explains how to run an approved
numerical campaign on a Slurm worker and import its evidence for local analysis.

See the [architecture](docs/architecture.md) and [overview](docs/agentic-research-factory-overview.md).

For development, install the optional test tools with `python -m pip install -e ".[test]"` and run `pytest -q` from the factory checkout.

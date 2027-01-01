# Agentic Research Factory v3

Start with [research planning](docs/research_planner.md) to choose specialists
based on a question, scientific goal and available evidence. Run
`research-factory campaign plan --request requests/request.md` for an advisory
plan or add `--plan-skills` to `campaign design` for a reviewed design.
Use `--skill-rounds 3` to let the planner add project specialists, address
review findings and produce a project with deliverables and acceptance tests.

Reusable, approval gated orchestration for sequential research measurements.
The factory owns charter validation, decisions, execution control, a local
event ledger, and MLflow tracking. Each research problem has an independent
Git repository with a goal, input and observation definitions, a measurement
script, and optional initial data. The active campaign path has no
problem-specific Python plugin or campaign design.

## Start a problem

Install v3 in its own Python environment:

```powershell
python -m pip install -e .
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

The decision policy can be seeded random search, Gaussian process expected
improvement, or Codex using a structured decision response. A project's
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

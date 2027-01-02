# v3b architecture

The central design question is how to investigate a problem. Choosing the
next measurement is one possible decision within a larger research workflow.
The [roadmap](../RESEARCH_SYSTEM_ROADMAP.md) tracks the transition from
the current planner and campaign runner to the design below.

## Testing a domain change

The [offline audit](acceptance-results/README.md) added a project with
public data by supplying a revision, an input alias and a replication target.
A changed input required fresh approval and triggered a discrepancy.
Use the [extension guide](workflows.md) to choose a project definition,
skill, tool or independent reviewer for a new requirement.

The [independent transfer protocol](independent-transfer.md) assigns the
question and evidence to an external project. The researcher controls
scope and permissions. A separate reviewer checks the evidence and a second
operator recomputes the result. The sealed grading key belongs to the
external evaluator and stays outside all three roles.

## Target architecture

| Layer | Owner | Responsibility | Examples |
| --- | --- | --- | --- |
| 1. General research agents | Factory | Make decisions, own deliverables and independently review work | Intake, design, execution, analysis, review, synthesis |
| 2. Reusable research skills | Factory or shared library | Specify how to perform and verify a method | Evidence synthesis, statistical inference, optimization, simulation |
| 3. Tools and infrastructure | Factory | Perform authorized operations and record provenance | Python or R execution, literature connectors, Git, MLflow, local or remote compute |
| 4. Independent research projects | Research team | Define the scientific question, domain knowledge, protocol and governance | Hypotheses, outcome definitions, approved code, data access rules, evidence and findings |

The planner connects these layers through a **workflow**. Each step should
name its prerequisites, responsible agent, methods, permitted tools, inputs,
expected artifact and a check that could fail. A workflow defines which
steps can proceed, which require independent review, and when to stop.
The same analyst can apply several skills across different workflows.

### Where a new requirement belongs

- Put subject matter, study definitions and confirmatory decisions in the project.
- Add a skill for a reusable procedure or statistical technique.
- Add a tool adapter for access to a new data source or execution environment.
- Define a workflow for a new sequence of research activities.
- Introduce an agent only when a distinct responsibility or independent
  decision warrants it. A reviewer who can reject an analyst's conclusion
  is one example.

For example, an injury project defines the outcomes and time windows. An
analyst applies a reusable method for detecting overlapping cohorts using an
authorized source ledger. A separate reviewer checks whether each comparison
has direct evidence. Changing the outcome definitions belongs in the project.

## Two feedback loops

**Capability development.** Work backwards from the decision before looking
at the available skills. Separate essential steps from helpful ones and
try existing capabilities first. For a missing method, propose a local
procedure, test it on examples and counterexamples, review it and reassess
coverage. Stop when coverage is adequate, work stalls or the budget expires.
Missing data, consent or authority must be resolved separately.

**Scientific investigation.** Review the proposed protocol, obtain approval
for the exact scope, execute permitted work and independently check the
evidence. Report supported conclusions and limitations. If the evidence
justifies another step, revisit the plan and seek renewed approval for any
change outside the authorized scope. Preserve the original protocol and
distinguish exploratory follow-up from confirmatory analysis.

The [workflow CLI](workflows.md) can bind a reviewed project to ordered
stages, test a local eligibility rule on labelled examples and run approved
procedures. Other generated profiles are advisory. Shared promotion requires
a separate code review. General scientific transfer remains under evaluation.

## Research modes

| Mode | Decision | Current support |
| --- | --- | --- |
| Fixed experimentation | Which approved input comes next in a predetermined schedule? | Schema 2 `fixed_schedule` |
| Adaptive experimentation | Which measurement is worth making given the observations so far? | Schema 2 Gaussian process and Codex policies |
| Evidence synthesis | Which sources directly support each comparison? | Screen a supplied corpus and map verified extractions to distinct cohorts. |
| Observational analysis | Can existing records support the requested estimate? | Paired rate differences, complete units and uncertainty. |
| Simulation | How would a design behave under stated assumptions? | Seeded power estimation for a normal mean with known unit SD. |
| Replication | Does independent recomputation support a prior result? | Recompute a mean from supplied observations against a frozen tolerance. |

These modes can be combined in one project. A review can also end
with a documented evidence gap without requesting an experiment.

## Current planning and execution boundaries

With skill rounds enabled, [planning](research_planner.md) produces ordered
work packages and checks. [The registry](../src/research_factory/role_contracts.py)
preserves four old IDs for historical snapshots. The active planner dispatches
these [methods](../src/research_factory/methods.py) and local profiles through
`project_specialist`. Reviewed packages identify the responsible agent
separately from the chosen procedure.

A ready specification can inform design. Measurement execution requires
a separate [approved charter](campaign_charters.md).

### Schema 2 measurement execution

The factory and each research problem live in separate Git repositories. A
multi-root workspace can show them together without mixing their histories.
The local path follows this sequence.

```text
research goal + initial data + budget + authority
  → validate charter and measurement contract
  → researcher approves exact version and code hashes
  → generic policy reads accumulated observations
  → validate proposed input against bounds and budget
  → invoke one local measurement command
  → validate response → local evidence + MLflow
  → repeat or stop
```

The factory owns the CLI, schema validation, decision policies, execution
gate, ledger and MLflow recording. The project owns its measurement code,
scientific directions,
initial data, charter, and interpretation. A new problem does not define a
plugin class, register an entry point, or write a campaign state machine.

The measurement command is a fixed argv vector in `research-factory.toml`.
The default script receives request and response JSON paths. The request
contains only controllable inputs. The response contains observations. The
runner checks finite numeric values and a matching measurement ID. Approval
pins the charter and executable inputs. Failed or interrupted work blocks
further execution until reviewed.

Adaptive policies use accumulated observations to propose the next input.
The Codex policy can also propose stopping. No policy can extend its own
authority, edit the measurement code or change the budget. The local runner
does not isolate project code from the network at the operating system level.
Use only reviewed measurement code. For a blind simulator benchmark, keep
the oracle outside the decision model's file access.

For numerical campaigns on a configured worker, see the
[SSH and Slurm guide](ssh-campaigns.md). Schema 1 charters and the
plugin-based exact-plan path are historical. New campaigns use schema 2.

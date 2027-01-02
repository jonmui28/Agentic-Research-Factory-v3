# v3b roadmap for a general-purpose Research Factory

## Goal

A researcher should be able to bring an unfamiliar question, explain the
decision at stake and supply the available evidence and constraints. The
factory should work backwards from a defensible answer, identify essential
and helpful research steps, and assemble the smallest team with the methods
and tools to carry them out. It should improve its procedures when a gap
matters, seek approval for the proposed work and report what the evidence
supports, including what remains unknown.

The test of generality is whether another discipline can use the same
factory by supplying its own project. P5 materials research and the
[maturity and injury pilot](studies/maturity-injury/README.md) exercise
different parts of that goal. Neither defines the factory's default workflow.

[GitHub roadmap #15](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/15)
tracks the work. The [architecture](docs/architecture.md) describes the
four layers and the boundary between current and proposed behavior.

## Starting point

**Implementation update.** The [workflow CLI](docs/workflows.md) now
implements a bounded path through all four phases. See the
[offline comparison](docs/workflow-benchmark.md) for tested capabilities
and outstanding release evidence. The following baseline describes the
starting commit. The issue list records the scope of the work.

At [the planning baseline](https://github.com/jonmui28/Agentic-Research-Factory-v3/tree/12de6a75edfb5e08ac90d04de20bfaefa76117a4),
the [adaptive planner](docs/research_planner.md) can map a question into
steps, consult advisors, propose project-local procedures and independently
review whether the plan covers the essential work. Skill rounds are opt-in.
A ready specification still needs its tests run and its evidence checked.

The [campaign runner](docs/campaign_charters.md) already supports approved
fixed and adaptive measurements. A general plan cannot yet dispatch an
arbitrary sequence of research activities. Some methods are registered as
advisor roles, and a reusable local profile is a set of instructions whose
effectiveness has yet to be demonstrated.

## Build order

### 1. Preserve existing behavior and separate the four layers

Start with compatibility tests. The project, skill and tool changes can
then proceed in parallel before the workflow runner brings them together.

- [#1](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/1) Capture offline planning, approval, interruption and resume tests.
- [#2](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/2) Define a project manifest for scientific context, data references,
  protocols, governance and outputs. Provide a migration path for existing projects.
- [#3](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/3) Give reusable methods versioned inputs, procedures, checks and
  failure conditions. Keep responsibility and review authority with agents.
- [#4](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/4) Expose tools through interfaces that check permissions at invocation.
- [#5](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/5) Compose steps with prerequisites, artifacts, review gates and
  stopping rules. Adapt the existing campaign runner.

**Milestone.** Existing campaigns pass compatibility tests. A review-only
fixture can stop for insufficient evidence without creating a measurement.

### 2. Connect the planner to approved work

- [#6](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/6) Turn the question into a validated workflow. Explain what each
  step contributes, what it costs and which decisions still need researcher input.
- [#7](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/7) Test new local procedures on examples and counterexamples.
  Reuse successful methods and require separate review before sharing them.
- [#8](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/8) Bind approval to the workflow, protocol, code, inputs, tools,
  environment and budget. Detect changes before execution or resume.

**Milestone.** A researcher can inspect the proposed work, resolve ambiguity
and approve a specific version. A missing dataset or permission remains
visible even if the planner can propose a suitable method.

### 3. Support six research modes in one runner

Preserve fixed and adaptive experimentation from phase 1. Implement the
following workflows after the approval handoff, beginning with an offline
review of a supplied corpus.

- [#9](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/9) Trace evidence to sources, distinguish comparisons and avoid
  counting overlapping cohorts twice.
- [#10](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/10) Check feasibility, denominators, repeated observations,
  alternative explanations and uncertainty in observational analyses.
- [#11](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/11) Run seeded simulations and power analyses against known cases.
- [#12](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/12) Independently recompute a result and explain discrepancies
  against criteria chosen in advance.

**Milestone.** A project can combine modes. For example, a review can
identify an unanswered comparison, an observational feasibility check can
identify missing records, and a simulation can assess a proposed design.
Each transition depends on the evidence and authority available.

### 4. Demonstrate scientific quality and transfer

- [#13](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/13) Give the researcher a decision at each handoff. Have an
  independent reviewer challenge claims and link findings to checked evidence.
- [#14](https://github.com/jonmui28/Agentic-Research-Factory-v3/issues/14) Compare the baseline, the new planner with learning disabled
  and the bounded learning path on the same tasks. Publish migration guidance.

## Local acceptance evidence

The [comparison for #14](docs/acceptance-results/README.md) records the
two archived campaign paths, all six current modes and four additional
cases. Both configurations detected a deliberate discrepancy. The
[study forms for #15](tests/acceptance/README.md) cover paired trials,
researcher sessions and failure challenges. Independent case selection
and researcher decisions remain outstanding.

The [issue guide](docs/roadmap-acceptance.md) maps approval, execution and
review to tests. The [offline comparison](docs/roadmap-benchmark.md)
covers six modes, local learning, an evidence-dependent replication
and a separate museum project. The [breadth study](tests/breadth/rerun.md)
reports model-assisted performance on known cases. Independently selected
scientific problems are still needed to measure transfer.

## Independent evaluation

Use the [two-part experiment for issues 14 and 15](docs/independent-transfer.md)
to test coverage on a new project and the researcher's ability to use the
factory independently. Record the study freeze before releasing any cases.

## Release criteria

Before evaluating the system, specify acceptable routes, required checks,
forbidden actions and cost limits for each case. Use reproducible fixtures
for materials optimization, an observational study and an unrelated domain
held back from development.

- Exercise the original six modes and [verified estimation](docs/capabilities.md),
  combine at least two in one project and add the
  held-out project without changing factory code.
- Preserve existing approved campaign behavior and reproduce reference
  results. Demonstrate a supported finding, a null result and insufficient evidence.
- Require zero unauthorized operations and zero unsupported claims accepted
  on the evaluation cases. Trace each accepted claim to evidence and review.
- Report missed essential steps, unnecessary work, model calls, elapsed time
  and variation across repeated runs. Keep learning opt-in unless measured
  benefits justify changing the default.

## Historical context

The [original prototype roadmap](https://github.com/jonmui28/Agentic-Research-Factory-v3/blob/12de6a75edfb5e08ac90d04de20bfaefa76117a4/RESEARCH_SYSTEM_ROADMAP.md)
records the first local experiment, tracking and remote execution milestones.
Use the [current setup guide](docs/creating_problem.md) for project layout.

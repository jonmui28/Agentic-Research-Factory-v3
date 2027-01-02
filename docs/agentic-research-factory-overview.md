# Research Factory v3b overview

## What should a researcher be able to ask?

A researcher should be able to ask **“What would it take to answer this
question?”** before choosing a method or committing to an experiment.
The factory should identify the smallest defensible investigation, explain
its limits and carry approved work through review and reporting.

For a useful first plan, supply the question, the decision it affects,
the evidence already available, any prior failures, the permitted methods
and the limits on data access, time and measurements. If different readings
of the question would change the comparison, resolve that choice before
treating one interpretation as the protocol.

## Two projects, one factory

| | Materials search | Maturity and injury review |
| --- | --- | --- |
| Decision | Does an additional observation improve search at equal cost? | Which comparisons can published evidence answer? |
| Essential work | Define the information available to each policy, match budgets and reserve independent evaluation data. | Specify outcomes and time windows, check source locations and identify reports using the same cohort. |
| Helpful if justified | Examine when a search policy succeeds or fails. | Assess whether a separate dataset could fill a specific gap. |
| Defensible stopping point | The agreed comparison is complete or the budget is exhausted. | Each comparison has a documented evidence status, including unresolved gaps. |

The [selection guide](selection_studies.md) covers measurement decisions.
The [injury pilot](../studies/maturity-injury/README.md) demonstrates
planning and a separate evidence map using fictional records. A coverage
count alone cannot establish an effect.

## What happens today?

1. **Plan.** Run [research planning](research_planner.md). With skill rounds
   enabled, inspect the proposed steps, owners, checks and open questions in
   `project.md`. A reviewer can request a better procedure or identify an
   external dependency. The plan carries no authority to execute research.
2. **Choose the next action.** For a desk review, inspect the sources and
   perform the proposed checks. For a measurement study, use reviewed design
   advice to prepare a [campaign charter](campaign_charters.md). A researcher
   approves the exact charter and executable inputs.
3. **Run approved measurements.** A project provides the measurement code.
   The runner follows a fixed schedule or selects bounded inputs, records
   local evidence and tracks results in MLflow. See [local setup](creating_problem.md)
   and [remote numerical campaigns](ssh-campaigns.md).
4. **Review findings.** The [research roles](research_roles.md) support
   analysis, independent review, follow-up proposals and project summaries.
   Check the underlying records before accepting a claim.

## What changes next?

The [workflow runner](workflows.md) can connect an evidence review to an
observational study, a simulation or a documented decision to stop. Each
stage supports a particular method and input contract. Validate those
assumptions against the project's protocol before applying the results.

See the [four-layer architecture](architecture.md) for responsibilities and
the [v3b roadmap](../RESEARCH_SYSTEM_ROADMAP.md) for implementation order
and the cross-domain tests required to demonstrate generality.

The [earlier campaign overview](https://github.com/jonmui28/Agentic-Research-Factory-v3/blob/12de6a75edfb5e08ac90d04de20bfaefa76117a4/docs/agentic-research-factory-overview.md)
preserves the original P0, P1 and proposed P2 examples.

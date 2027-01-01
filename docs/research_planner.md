# Choose a research team from the question and goal

Use the shared factory from a problem directory. The planner considers the
researcher's question, context, constraints, available methods and project
goal. Its job is to decide what expertise would change the next decision.

## Plan a project

For a review, ask what can be established before seeking participant data.
Run this example from the factory root.

```powershell
research-factory campaign plan --request studies/maturity-injury/request.json --goal "Decide which comparisons existing evidence can answer and what data are missing" --max-measurements 0
```

For a sequential search study, specify what the policies can observe. Run
this example from a problem directory.

```powershell
research-factory campaign plan --question "Does adding a structural readout acquired at each paid observation improve search over composition alone on independent archives?" --goal "Find higher values of the target sooner at matched evaluation budgets" --method "Composition EI" --method "Structure-assisted EI"
```

The planner reads the project's scientific goal from `research-factory.toml`
when present. An inline goal adds context under that definition. With no
explicit goal, it uses the question and accompanying request to infer the
objective. Include current evidence, prior failures, access limits and the
decision at stake in a structured request's `context` and `constraints`.
Use `--project-dir` when the request and project live in different places.

## What the planner does

1. The factory validates the request and includes the project's budget and
   goal. An explicitly requested literature pass runs first under the existing
   source policy. The planner and consultants have web search disabled.
2. The planner assigns each selected advisor one task and explains the choice.
   It can return zero assignments, open questions and a suggested next step.
   It can also recommend later factory roles and identify what inputs they need.
3. The factory checks the whole schedule before calling advisors. Each advisor
   sees the same research context plus its own assignment and returns proposals,
   evidence requirements and limitations. Advisors work independently.
4. Read the JSON output and the record at `plans/_designs/<id>/design.json`.
   It preserves the skill catalog, decision, deferred tasks, consultations and
   invocation history. A plan ends at this point. Follow-up recommendations
   describe future work and carry no execution authority.

For a single run through design and review, use `campaign design --plan-skills`
with the same inputs. This runs planning again and supplies the plan and
advice to intake. The designer and independent reviewer follow the existing
workflow, including selection rules for projects with a selection goal.
Plain `campaign design` retains its original call sequence. Use the standalone
plan for reviews and feasibility questions that require no measurement design.

## Choosing skills

| Advisor | Decision it informs |
| --- | --- |
| `evidence_synthesis` | Which studies address the comparison directly, which cohorts overlap, and which findings can be combined? |
| `dataset_feasibility` | Can accessible records be linked at the precision and coverage the question requires? |
| `observational_methods` | Can timing, risk periods, repeated observations and alternative explanations be separated? |
| `policy_replay` | Would two decision policies receive comparable information, costs and independent evaluation? |

For example, comparing publications can require evidence synthesis even when
no archive is available. A question about the same athletes' exposure after
two milestones may instead require observational methods. An archive search
can require dataset feasibility in either project. The project name never
sets the team.

To add an advisor, register its role in `ROLE_CONTRACTS` with the
`specialist-input.v1` and `specialist-advice.v1` schemas. Add its versioned
Markdown file to `agents/`. Write a first heading that states the decision
the advisor can help with. The catalog reads that heading automatically.
Roles with other contracts are available for subsequent recommendations.
The factory checks role definitions against the active agent lock. A
previously frozen campaign needs its original definitions for replay.
Keep study definitions, comparison keys and data files in the problem workspace.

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

## Let the factory close its own skill gaps

Run from the problem folder with the updated factory installed. The following
command asks for a project specification and allows three rounds of review.

```powershell
research-factory campaign plan --project-dir . --request request.json --skill-rounds 3
```

Use the same setting on `campaign design` to feed the reviewed work packages,
criteria and advice into scientific intake, design and independent review.
Make the loop automatic for `campaign plan` and `campaign design`
by adding this table to the problem's `research-factory.toml`.

```toml
[planning]
skill_rounds = 3
```

The command line takes precedence. Zero uses the original fixed catalog.
Projects without a planning setting keep the original behavior.
A skill round is separate from a design
iteration. The factory makes one work-mapping call per adaptive run. Each
round then uses a team planner, up to four advisors and a separate capability
reviewer. Choose one to four rounds, with at most two new specialists per
round. If the planner puts a saved consultation profile in a follow-up slot,
one additional planning call can correct it in that round. Four rounds can
use up to 29 planning calls, plus any requested literature and design work.

1. Before seeing the skill catalog, the work mapper infers a route from the
   question, goal, available methods, constraints and any supplied evidence.
   Each step names the capability needed, the reason it matters and its
   prerequisites. Essential steps protect the validity of the requested
   deliverable. Helpful steps may be deferred. The route stays fixed across
   rounds so the planner cannot silently drop difficult steps.
   The planner reads this route, prior project skills and existing factory roles.
   It sets acceptance criteria once. It can assign an existing advisor or define
   a project skill with a capability, procedure and verification rule.
2. The factory validates assignments before dispatch. An advisor receives its
   assignment and research context. A new profile runs through the registered
   `project_specialist` advisor with web and shell access disabled. The profile
   is structured input to a fixed role. It grants no new execution privileges.
3. The reviewer combines the advice into ordered work packages with owners,
   inputs, procedures, deliverables and acceptance tests. It checks every
   original criterion. The factory verifies the step numbers and prerequisite
   order. A ready project must have an owner and a work package for every
   essential step. The reviewer can add procedures for omissions it discovers
   under the affected step. A correctable gap sends its reason and requested fix
   to the planner. The next round can add expertise or give a specialist a
   revised task. Earlier advice remains available. Duplicate tasks are skipped.
4. Read `project.md` next to the structured `project.json` and design record.
   `ready` means the design has
   a proposed way to check every criterion. A researcher still needs to run
   those tests and assess the evidence. Each unresolved check states the next
   action. An external blocker, repeated schedule or exhausted budget stops
   before design intake with exit code 2 and a partial project specification.
   Invalid plans and failed calls return 1. The normal execution gates apply.

The full record keeps the initial profiles, proposals, consultations and
reviews. Only a ready team can add reusable profiles to
`plans/_skills/catalog.json` under the project root. The next adaptive run
receives those definitions alongside built-in capabilities. Local IDs start
with `local_` and cannot replace registered roles. Keep the catalog in the
problem workspace, review it before sharing and remove obsolete profiles there.
At most 24 profiles fit per project. Historical literature runs use an isolated
in-memory catalog to protect the cutoff. Each invocation retains its normal
role lock and input digest. Skills are suggested methods and require empirical
validation for the new project. They never edit factory source or install tools.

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

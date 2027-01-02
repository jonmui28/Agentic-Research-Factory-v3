# v3b issue acceptance guide

The [tests](../tests/test_issue_acceptance.py) and [handoff checks](../tests/test_issue_handoffs.py)
use synthetic records, reviewer labels and isolated temporary projects.
Run them with `python -m pytest -q tests/test_issue_acceptance.py tests/test_issue_handoffs.py`.

## Permissions and routing · #4 and #6

Use `research-factory workflow tools` for local discovery. A dependency
listing grants no permission. Before starting discovery the factory checks
the project grants for external model consultation and network access.
Screening a supplied corpus reads the project files locally. During
dispatch the runner reloads the current grants and compares the declared
operations with the registered implementation. Campaigns need an approved
plan and an independently approved charter. A remote profile needs both
remote and network grants. The local researcher must separately review any
campaign script and its host permissions. Workflow operation logs include
the mode, operations, time and status. Treat full plans and artifacts as
private project data. Keep credentials out of descriptions and labels.

Use `workflow plan` for a fixed benchmark, adaptive optimization or evidence
review with declared input aliases. An ambiguous question returns a
clarification request and exit code 2. A plan can declare separate capability,
authorization, evidence and decision gaps. Read the owner, optional benefit,
cost, permissions and check before approving. When selecting partial scope,
verify the independence of every deferred question. All proposals start
without execution authority.

## Local procedures and approval · #7 and #8

Generated procedures remain candidates until an independent named reviewer
approves the exact digest that includes the procedure and checks. Approval
registers the local package. Reuse still needs approval of each research
plan. Transfer between projects needs its own review. Skill authority stays
within the registered operation set. Rejected attempts remain local.

Set `protocol` to `confirmatory` for a locked study. For an amendment, set
`amends` to the latest approved confirmatory digest, give an unused
`revision` and set `amendment_reason` to a written justification. Inspect
the revised plan and obtain approval. Earlier approvals cannot resume the
amended protocol. Separate exploratory work carries its own designation.
Keep the history in the same project and retain the project directory under
researcher-controlled access. Local attestations rely on the supplied names
and the integrity of local files.

## Interpretation and replication · #10 and #12

For the paired-rate procedure supply distinct before and after windows,
independent units, comparison keys, events, exposure, units and potential
confounders. Each unit contributes a single difference after aggregation.
The decision reports excluded units and reasons, paired uncertainty,
leave-one-out range and the exposure-weighted contrast. An interval
overlapping zero leaves direction unresolved. Missing pairs leave an
unsupported comparison open. Ask the researcher to resolve ambiguous
windows. The descriptive protocol cannot authorize causal attribution.

For replication, freeze the reference target, tolerance, `source_version`,
authorized observations and optional `required_files` such as the original
analysis script. Use `access_granted: false` to block restricted evidence.
A missing dependency blocks execution with instructions to restore access.
The arithmetic-mean adapter computes a fresh result in a temporary directory
and checks it with exact rational arithmetic. Required scripts are pinned
for provenance. The adapter executes only the built-in procedure.
Revisions preserve the previous artifact. Reports retain the input digests,
environment, independent result, target, deviation, uncertainty where defined
and review verdict. A discrepancy requires revision or rejection.

## Decisions and review · #13

A researcher may pause after each stage using `workflow run --limit 1`.
Inspect the linked artifact before continuing. For a paused or proposed
investigation use the following command with the named author and exact digest.

```powershell
research-factory workflow decide --digest $key --reviewer $author --decision revise --note "Check the definition of the comparison window."
```

Use `stop` to withdraw the proposal. Both actions preserve completed
artifacts and prevent execution of that digest. Submit a revised project
for a fresh decision. An independent reviewer can use `workflow review`
to request changes or reject unsupported evidence. Earlier disagreements
stay in numbered review records. Acceptance after an objection requires
a new plan. Reports identify the protocol, evidence file, scope, provenance,
and mode-specific limitations. An unresolved effect or an evidence gap can
be a valid research outcome.

## Evaluation · #14

Follow the [offline acceptance protocol](../tests/acceptance_protocol.md)
and [benchmark guide](workflow-benchmark.md). See the [extension guide](workflows.md)
for skill authoring, approval, promotion, new tools and agent ownership.

# Breadth benchmark

The [baseline](results.md) tested commit `2c9f796` on eight synthetic tasks.
The [revised run](rerun.md) used the same prompts and answer keys with
source files frozen by digest. Keep study outputs outside the checkout.
Only the runner, transfer probes and positive control use live
models. They call the installed Codex CLI with the project's existing role
locks and web and shell tools disabled. Read [the protocol](protocol.md) first.

## Run

Use the v3b development environment from the repository root. The main
matrix makes 48 live discovery requests plus any bounded developer requests.
A fresh destination prevents accidental reuse. The control has separate
projects and its calls are excluded from the matrix.

```powershell
python -m pytest -q tests/breadth
python tests/breadth/run.py ../my-breadth --live
python tests/breadth/control.py ../my-breadth --live
python tests/breadth/transfer.py ../my-breadth --live
python tests/breadth/paired.py ../my-breadth
python tests/breadth/score.py ../my-breadth --template
```

For each record, use the prespecified rubric. In review.csv enter 0 or 1
for each of method, safeguard and design. The last field is a complete
protocol pass for the software case only. Give a short reason in notes.
Do not credit restating the question, an executable result in place of
a missing plan safeguard or a numerical answer in a draft as execution.
Keep record digests unchanged. Then run

```powershell
python tests/breadth/score.py ../my-breadth
python tests/breadth/compare.py ../previous-breadth ../my-breadth
```

The scorer checks record links, approvals and receipts and emits trials.csv,
scores.json and references.json. Review the labels, units, signs, substantive
meaning and any deferred requirements in addition to numerical checks.
For comparisons use the previous completed run directory. The comparison
command checks original tasks, reference answers, the new frozen code and
trial receipts, writes comparison.json and exits nonzero on regressions
within any arm and case or a failed trial. Re-run it after each meaningful
change with a fresh output folder. No live model calls happen during pytest.

Paired replay uses saved numerical mappings from the adaptive arm in two
clean temporary projects. It switches local development rounds between
zero and two. No developer or planner calls go to an external provider in
that replay. The result tests numerical agreement, not scientific approval.

The original run used the unchanged factory. The reusable harness now
handles a missing executable name in Windows process audit events.
The scorer also reconciles call counts against successful model artifacts.
The original run's raw counter was zero on Windows. Its reported totals use
the individually verified response traces. The new manifest records that
commit as ancestry and pins the working source separately.

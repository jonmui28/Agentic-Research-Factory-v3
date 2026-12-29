# Reviewing a prediction after a measurement

In new AdaptiveStudy runs the planner registers a list of conditions before
each follow-up. The coordinator checks them before the next call, including
the final review. The study's ranking function selects the fit. The scientific
conclusion is recorded separately. The baseline has no previous test to audit.

For example, suppose a smaller error and three fold wins together would support
a feature group. A much larger error would favor the competing explanation.
Return these conditions with the proposal.

```json
[
  {"metric": "mae", "reference_step": null, "comparison": "<", "threshold": 74.5, "purpose": "support"},
  {"metric": "fold_wins", "reference_step": null, "comparison": ">=", "threshold": 3, "purpose": "support"},
  {"metric": "mae", "reference_step": null, "comparison": ">", "threshold": 79, "purpose": "challenge"}
]
```

At 75.18 MPa and two wins, all three conditions are missed. The new fit
can still replace a 76.33 MPa incumbent. The evidence for the explanation
is unresolved. A missing fold count would be unmeasured. Report a count
from the same paired comparison in the development metrics when testing
a fold-win condition.

Each condition compares the named metric to a constant. For change from
a previous development step, set reference_step to its zero-based step
number. The coordinator compares current minus reference with the threshold.
For an error reduction greater than 1 MPa, use < and -1. Supply measurements
in consistent units. A missing operand is unmeasured. All checks in one
direction must be met. Missing observations, both directions passing or
neither direction passing leave the criterion unresolved. Passing a test
alone cannot establish causality.

Read history[i].condition_audit for the original cutoffs, values, references
and outcomes, history[i].fit_decision for the selected design and rationale,
and history[i].scientific_conclusion for the agent's interpretation. The
coordinator computes the comparison and selection. Check the interpretation
for scientific overreach during review.

New adaptive_planner responses use adaptive-decision.v2. Register at least
one condition per experiment. Return an empty list on stop. Include
fit_rationale and scientific_conclusion on every response. Legacy v1 custom
callbacks can continue their original workflow. Start a fresh study with the
new role definitions and retain old definitions for exact replays.

## Custom studies

A study-specific role that bypasses AdaptiveStudy can use the same evaluator.
Save the conditions with the original proposal before measuring and give the
next analyst the result alongside the original proposal and measurement.

```python
from research_factory.condition_audit import evaluate_conditions

audit = evaluate_conditions(
    proposal["conditions"], observed={"mae": 75.18, "fold_wins": 2},
    prior={0: {"mae": 76.33}},
)
```

Use only authorized development observations. Reports involving qualitative
conditions should give each condition, its evidence and its status in the
results analyst's findings. The analyst and reviewer handle those judgments
in prose.

## Analysis reports

The results analyst returns research-analysis.v3. Each condition_checks entry
cites evidence for a met, missed or unmeasured judgment. The reviewer checks
completeness and direction against the original plan. fit_decision and
scientific_conclusion each carry their own citations when applicable. Old
v2 reports remain readable. The analyst interprets conditions expressed in
prose. AdaptiveStudy evaluates the registered numeric comparisons in Python.

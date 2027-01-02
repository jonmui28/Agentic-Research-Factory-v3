# Live validation in open-ended fitting studies

Use `research_factory.live_validation.LiveValidation` to expose a second development check to the next experiment designer. The primary score is a nonnegative loss such as MAE or 1 minus ROC AUC. Lower is better. Steps start at zero.

Reserve the second panel from the development pool before any proposals. Fit every predictor on the same primary rows, with fixed inner folds. For the panel measurement, refit on all primary rows and score on the reserved rows. Use the same model seed throughout. Only the study coordinator holds the panel labels.

```python
from research_factory.live_validation import LiveValidation
from research_factory.model_roles import invoke_role, locked_agents

selection = LiveValidation(confirm=True, metric="loss", margin=0.01)
with locked_agents(lock_path):
    for trial in range(10):
        request = selection.request(goal, protocol, initial, budget=10)
        design = invoke_role("open_research", request, {})
        validation, panel_loss = measure(design)
        selection.observe(design, validation, panel_loss)
    selected = selection.incumbent
```

Register the role and freeze its definitions before the study. The study supplies the problem, protocol, initial dossier and measurement function. Include training and fold diagnostics in `validation`. Keep secondary scores separate and exclude final test evidence from all role packets.

A strict gain up to and including 1% relative to the selected model requires lower panel loss on the same examples. Ties retain the incumbent. Larger primary gains advance directly. Each checked comparison enters history before the next proposal, including both scores and the outcome. A rejected proposal stays in the record. Because the same panel informs multiple decisions, its scores are development evidence.

For a matched control use `confirm=False`. Use identical splits, initial fit and numerical budgets in each arm. The control discards panel scores. Lock every selection before refitting on all development data and evaluating once on the final test. Report the final quality and each disagreement that changed a later design.

## Designing a follow-up that can distinguish explanations

After the first measurement, the open designer receives a comparison instruction
each time it can propose another fit. The catalog planner receives it after the
baseline. Both agents see their own earlier measurements and forecasts.

For example, a forest may benefit from sampling fewer features if individual
trees tend to make the same errors. It may suffer if one essential predictor is
often missing from those smaller samples. Hold the rows, seed, transformations
and tree count fixed. Change only the number of features considered at a split.
Register forecasts before fitting, such as MAE at most 85 MPa under the first
explanation and at least 89 MPa under the second. An 88 MPa result is unresolved.
A result can favor a prediction without establishing the physical cause.

Use only metrics the worker returns. If available evidence cannot distinguish
the explanations, name the missing measurement and label the next fit exploratory.
At closure the agent reviews its last comparison without requesting another fit.
The study ranks models independently of the agent's interpretation.

For a matched replay, pass `compare_explanations=False` to `request` in the
control branch. Keep the same confirmation policy and initial evidence in both
branches. Set this option consistently throughout each branch. This reproduces
the earlier protocol without modifying a frozen role definition.

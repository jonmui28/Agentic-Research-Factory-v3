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

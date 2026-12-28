# Planning a selection study

When measurements are expensive and their order matters, specify the quantity the researcher will score, the direction of improvement, who counts and how many acquisitions are available. Complete the problem definition **before intake**. Use an absolute cutoff only if the scientific question supplies one. An acquisition trigger governs the next batch. It is separate from an endpoint such as pass or fail.

```toml
[scientific_goal]
target = "Predict transport time for previously unmeasured sites"
unit = "s"
criterion = "Compare the absolute prediction errors on a sealed external cohort after the last refit."
[scientific_goal.selection]
metric = "Holdout mean absolute error"
direction = "minimize"
population = "All eligible sites in the independent validation cohort with equal weights"
budget = 50
```

Use the ordinary `campaign design` entry point. Supply the eligible measurement methods, mechanisms and realizable feedback diagnostics in the request. The study query budget must fit within the caller's cap. It applies per policy, including the offline shadow runs. Calculate and authorize the full cost of controls separately for paid studies.

1. The designer explains what the method optimizes and identifies a different question that would change the choices. It gives a complete frozen comparison, matched controls, a falsifiable assumption, a numeric condition and an alternate method. The reviewer sees the researcher's objective directly on each iteration.
2. Before revealing measurements, save the original forecasts, deterministic tie convention, all candidate IDs, reviewed design and the first method’s full budget-sized ordering. Store the returned digest independently in the study registration. The factory rejects replacement, invalid IDs, repeated observations, non-finite evidence and budget overruns.
3. Call the selected method using only outcomes already obtained. Lock predictions and the ordered new IDs before releasing the next batch. Calculate the declared signal in the study’s numerical worker. Evaluate the same test after each release. If it no longer holds, return to the initial method. Record every decision, including cases where the rule stayed the same.
4. Score the locked list on the same endpoint and cohort. Include a second control that refits normally while holding the acquisition method fixed to distinguish model updates from strategy changes. Quantify how much the lists and their scientific outcomes differed. Each follow-up should price only its own action. Compare studies on consumed measurements, including failed attempts.

```python
from pathlib import Path
import json
from research_factory.selection import SelectionRecord

plan = json.loads(Path("design.json").read_bytes())
record = SelectionRecord.from_review(plan, eligible=candidate_ids, frozen_order=initial_ranking[:50])
fingerprint = record.freeze(Path("study/baseline.json"))
first = record.choose([], None, fingerprint)
# After an authorized release, use the IDs in the ledger and the predeclared calculation.
next_batch = record.choose(queried_ids, measured_signal, fingerprint)
```

`choose` returns the method, trigger state, remaining budget and digest. The method is null at exhaustion. The study runner owns the history, scientific calculation of evidence, tie handling, ranking, approval checks and release boundary. Record the original digest outside the mutable experiment state to detect tampering. Review indicates scientific readiness only. Existing projects without the selection table keep the standard design contracts.

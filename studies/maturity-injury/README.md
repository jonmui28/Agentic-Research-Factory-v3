# Maturation timing and injury incidence

The pilot asks which published cohorts can answer each question and which
historical datasets could fill gaps. The first step is a protocol review.
The example records below are fictional. Keep real extraction files in the
study workspace outside the factory checkout.

Run these commands from the factory root with this checkout installed.
The [planner](../../docs/research_planner.md) selects specialists from the
question and objective. The first command invokes model roles for a review
protocol. The second runs the study's local evidence map on example records.

```powershell
research-factory campaign plan --request studies/maturity-injury/request.json --goal "Identify answerable comparisons and data gaps" --max-measurements 0
python studies/maturity-injury/evidence_map.py studies/maturity-injury/example.csv
```

## Review register

After screening, export one row for each report, cohort and comparison being
assessed. Copy the header from [example.csv](example.csv). Use a stable citation
such as a PMID or DOI for `report_id`. Assign the same `cohort_id` to reports
on the same athletes. Resolve suspected overlap before verification. Record
the page, table or figure in `locator` and justify the decision in `reason`.
Quote CSV fields containing commas.

Reviewers assign `directness` as `direct` or `indirect` for each comparison.
Use the agreed population, injury definitions, exposure and windows from the
protocol. PHV means peak height velocity.

| Comparison | Requirements for direct evidence |
| --- | --- |
| `interval_vs_before` | Injury incidence between PHV and menarche compared with incidence before PHV, with both landmarks linked to the athletes and exposure in both periods. |
| `interval_vs_after` | Same interval compared with time after menarche, with both landmarks and exposure. |
| `bone_phv` and `tendon_phv` | Separate tissue-specific injury rates near PHV and in the reference window. |
| `ligament_menarche` | Ligament injury rates near menarche and in the reference window. |
| `tissue_difference` | An explicit comparison of timing effects across tissues accounting for both landmarks and exposure. |

Set `status` to `pending` until someone checks the source and resolves any
disagreement. Only `verified` records enter the counts. Within each comparison,
a cohort contributing both kinds of evidence counts once under direct evidence.
All verified source rows remain visible. A zero means no qualifying verified
record in this file. The map reports coverage and leaves effect estimation,
bias assessment and dataset access decisions to separate review.

For the example, `bone_phv` has two reports and one direct cohort.
`interval_vs_before` has one indirect cohort. The ligament record awaits
verification. Use the map to find gaps before considering a cohort reanalysis.

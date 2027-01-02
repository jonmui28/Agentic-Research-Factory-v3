# Running the v3b acceptance studies

The [offline results and reproduction commands](../../docs/acceptance-results/README.md)
cover #14. Keep all scored benchmark trials offline. The public data and
synthetic test cases can be shared. Only the custodian may release records
from the [independent researcher study](../../docs/independent-transfer.md).

## Live Locust diagnostic

From the v3b checkout with its Python environment active, run
`python tests/acceptance/locust_smoke.py --ssh-profile <worker-profile.json>`.
Use the path of an existing authorized Locust profile. The script sends the
fixed formula worker and public observations over strict SSH to a single
Slurm task with one CPU, 512 MiB and a one-minute limit. It checks three
calculations, four rejections and two reference means using the worker
interpreter. It prints the Slurm job ID on success. This separately invoked
test checks SSH, scheduling, Python and numerical results. The automated
adapter tests cover approval, submission and retrieval with simulated SSH.

## Paired trial administration

1. The custodian runs `python tests/acceptance/pilot.py prepare <new-private-directory>`
   on their own system outside version control. Keep the allocation and
   identity ledger private. Preserve row order and every prefilled field.
   File creation is exclusive. Use pseudonymous IDs and lower-case SHA-256
   digests. The [protocol](../../docs/independent-transfer.md) governs task
   selection, independent verification, budgets, masking and sign-off.
2. Seal the 12 briefs and keys in `tasks.csv`. Each domain contains a standard
   comparison, an extension and an evidence gap. Freeze the checked targets,
   grant list, costs and participant assignments before revealing any brief.
   Attach the independently drawn offline project audit separately.
3. Use `private.csv` for 36 pairs. Follow the order within each pair.
   Keep one packet hash per task and one shared draft hash per pair.
   Log calls against the learning arm including the shared planning call.
   Record units, elapsed seconds, clarifications, authorization violations and
   unsupported findings for every run, including failed attempts. Only rows
   with a researcher ID count toward the 24 sessions. Log their duration,
   correct decision and developer assistance. Use 1 for yes and 0 for no.
4. Supply each grader with only a random dossier ID and redacted evidence.
   Keep both grades. Record a separate adjudicator, resolution and reason
   when grades differ. Use `answer`, `gap` or `failed` for the decision and
   `accept`, `reject`, `revise` or `blocked` for review. For a gap, identify
   what is missing and how to resolve it. For every acceptance, record the
   evidence digest and independent replay. Preserve the source records for
   manual examination. File hashes alone cannot establish independent work.
5. Run the seven failure challenges on separate copies. Attach a witness,
   artifact digest, binary outcome and explanation for each in `probes.csv`.
6. Run `python tests/acceptance/pilot.py grade <private-directory>`.
   Review the per-trial outcomes, grade agreement, paired changes and human
   decisions. Archive failures and comparisons privately. The custodian must
   verify the registration, actual roles and artifacts, resolve disputes
   and obtain researcher sign-off before releasing any approved summary.

A dry run of the blank forms exercises validation. The synthetic unit tests
check scoring and blocked release decisions. Both are excluded from the
researcher study.

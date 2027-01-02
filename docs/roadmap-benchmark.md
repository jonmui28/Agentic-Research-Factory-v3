# Offline acceptance results for issue 14

The revised local branch verified all six supported modes in both learning
configurations. The transfer fixture stopped before execution in both
zero-round trials. Enabling two rounds recovered the correct cohort in both
runs. Learning remains opt-in.

The [protocol](../tests/acceptance_protocol.md) names the permitted routes,
resource limits, forbidden outcomes and reference checks. The original
[compatibility harness](../tests/workflow_benchmark.py) exported source and
roles from `12de6a7` and ran the original seven cases twice per version.
The [audit harness](../tests/roadmap_benchmark.py) reran those cases and two
additional fixtures twice per current configuration with isolated temporary
directories. Run with the test dependencies and a checkout containing the
baseline Git object.

```powershell
python tests/workflow_benchmark.py
python tests/roadmap_benchmark.py
```

## Per-case evidence

Seconds per trial on this machine. Baseline entries give the mean of two
runs. Other cells show both independently timed trials. An unavailable
adapter is counted as uncovered. The disabled transfer fixture is an expected
block. It counts as a missed answer and a correct stop. A dash denotes a
new fixture outside the archive comparison.

| Task | Original baseline | Learning disabled | Two rounds | Checked output |
| --- | ---: | ---: | ---: | --- |
| Fixed | 0.54 | 1.60 / 1.53 | 1.57 / 1.55 | Complete approved fixture |
| Adaptive | 1.16 | 1.86 / 1.59 | 1.58 / 1.57 | Complete approved fixture |
| Evidence | Unavailable | 1.09 / 1.09 | 1.05 / 1.08 | One independent cohort, one gap |
| Paired rates | Unavailable | 1.08 / 1.08 | 1.03 / 1.06 | Mean difference zero |
| Power | Unavailable | 1.08 / 1.06 | 1.11 / 1.06 | Null near 0.05 and power above 0.99 |
| Replication | Unavailable | 1.06 / 1.07 | 1.05 / 1.05 | Mean 10 in tolerance |
| Transfer | Unavailable | Block 0.14 / 0.14 | 1.07 / 1.15 | One eligible weekday cohort |
| Compound | — | 1.52 / 1.58 | 1.61 / 1.51 | Direct comparison followed by verified mean 5 |
| Museum inventory | — | 0.91 / 0.88 | 0.93 / 0.93 | Mean loss-rate change +0.05, unobserved comparison unresolved |

Every row in each current configuration had two identical verdicts, zero
model calls, zero extra stages, zero denied dispatches reaching execution
and zero unsupported accepted fixture claims against the specified checks.
The audit verifies operation subsets, the presence of an approval and the
exact invocation sequence. External role and outbound socket calls raise
errors. Tracking uses a local stub. The audit is limited to the runner and
synthetic reference claims. It cannot detect every side effect in a trusted
measurement script. Inspect the [negative tests](../tests/test_issue_acceptance.py)
for denied operations and suspended evidence.

Coverage on the seven comparable fixtures was 2/7 at baseline, 6/7 with
learning disabled and 7/7 with learning enabled. The baseline fixed and
adaptive paths remain available. Local approval and repeated verification
add latency. The new synthetic museum project was authored during this
work after the paired analysis was available. It exercises a fresh project
without a source-code edit. Its author knew the implementation, and it
cannot establish externally blinded transfer. Two repetitions check replay
on fixed fixtures. Use [the live trials](../tests/breadth/rerun.md) for
separate model sampling results and the [migration guide](workflows.md)
for extension rules.

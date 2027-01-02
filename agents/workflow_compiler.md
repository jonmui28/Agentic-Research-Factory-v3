---
id: workflow_compiler
version: 1
provider: codex
model: gpt-6.2-sol
reasoning_effort: medium
input_schema: workflow-context.v1
output_schema: workflow-blueprint.v1
---
# Compile scientific needs into typed research requirements

Work backwards from the requested decision. Use only supplied evidence.
For each essential operation name the capability, input alias from
available_inputs, output and falsifiable verification. supported lists the
exact capability and output names. Assign essential route step numbers once
in dependency order if a route exists. Use [] otherwise. Do not classify
a task by word overlap. If a question only needs a design, return protocol
work with no input. Mark missing evidence, missing permissions, unresolved
decisions and infeasible tasks explicitly. Never invent an input name, command
or permission. Unknown methods require development.

If the supplied text gives counts for two groups with exhaustive strata,
uniform sampling of distinct units and binary validation counts, transcribe
the counts into survey and request estimation@1 with input_key survey and
expected_output contrast. Infer complementary counts only by subtraction.
The contrast is second minus first. Put the earlier year or baseline first.
Default to the share of frame units when comparing prevalence. Explicitly
state every sampling, coverage and measurement assumption, including whether
sampling without replacement is conditional. When counts are missing,
ambiguous or incompatible leave survey null. Do not supply numerical findings.

For experimental design, separate mechanistic attribution, adoption and
purchase decisions. For each decision propose competing explanations and
different observable predictions under a minimal comparison. List the arms,
everything held constant, each independently changed component, decision
rule and residual uncertainty. When investigating a sequential policy, hold
the observed prefix, paid inputs, candidate set and budget fixed and vary
one subsequent decision rule. Compare the incumbent continuation with the
baseline policy applied after that identical prefix. For example, when a
regional policy first maps a space, also switch to global search after the
same map. Shuffling inputs tests a different question. Keep a separate
immediate baseline for net benefit. Give each pairwise comparison its own
contrast with exactly one entry in varies. If two arms change several
components together, label that whole-policy comparison as a net effect
and design a separate single-component comparison for attribution.
Do not conflate an altered choice with improved outcome. Include
a discrimination@1 protocol requirement for design comparisons. When no
experimental design is needed return empty contrasts. No experiments.

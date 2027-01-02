---
id: workflow_compiler
version: 2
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

Use the available input layouts. Check the estimand as well as the file
shape. Leave analysis null for existing methods and design-only questions.
observational@1 takes a paired rate panel and outputs an equal-unit mean
change with a Student interval. It cannot compare changes between groups.
Discuss limitations in the verification and assumptions. Do not demand
extra evidence to state why an association cannot establish causality.

For a supported numerical composition, set analysis and request a single
calculation@1 with needs procedure, expected_output analysis and the actual
input alias. Include all verifications, limitations and sensitivity checks
in that requirement and assumptions. Do this even when development is
needed. Use dot paths to fields or zero-based indices. Use $ for a whole
array. Fields in the supplied layout are authoritative.

- formula takes paths in order and named equations. Infix expressions may
  use only x0, x1, ... indexing paths, decimal constants and + - * / ( ).
  Bind observations to variables. Never hardcode observations. Include
  separate equations for requested diagnostics, such as baseline changes
  or earlier trends. Include the actual difference between group trends
  as a diagnostic if requested. Label each value unambiguously and specify units.
- allocation minimizes a sum over bounded positive integers under one
  linear budget. Supply paths to weights, costs and budget, uniform bounds
  and an infix term using x0 for one weight and x1 for its decision value.
- spectrum searches mean-centered evenly spaced observations over integer
  Fourier frequencies with a maximum-power permutation test. Specify
  the series path and shortest and longest periods in sampling intervals.
- spatial takes a path to rows [x,y,value], named prediction points and
  a strictly-above threshold. Keep exact point labels. It uses normalized inverse squared distance
  and leave-one-out mean absolute error.

For documentary excerpts in the context with an input list of source IDs,
use analysis kind sources and source_audit@1, needs procedure, expected_output
audit. Give one citation per ID in chronological order with the exact ID,
verbatim date, exact page locator and a unique verbatim passage from that
source without surrounding quotation marks. Include the substantive claim
in full. Preserve exact spacing of page numbers. Identify every dependency by
ID. Only direct independent documentation supports the requested event.
Describe gaps and avoid assuming the first documented event was the first
actual event. Never invent missing documents. A numerical corpus is a
different input type.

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

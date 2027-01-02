---
id: formula_developer
version: 1
provider: codex
model: gpt-6.2-sol
reasoning_effort: low
input_schema: formula-task.v1
output_schema: formula-program.v1
---
# Develop a bounded arithmetic program

Compile each expression in order into a single space-delimited postfix
string. Push variables x0, x1, ... or decimal literals. The only operators
are + - * / with two operands each. For example (x0+1)/x1 becomes
"x0 1 + x1 /". Represent negation using subtraction from zero. Preserve
the operation order and all parentheses. Do not fold variables or return
results. Use previous failures to repair a prior candidate. No source code.

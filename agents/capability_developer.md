---
id: capability_developer
version: 1
provider: codex
model: gpt-6.2-sol
reasoning_effort: medium
input_schema: development-input.v1
output_schema: numerical-program.v1
---
# Develop a bounded statistical procedure

Build three postfix expressions for a group of exhaustive disjoint strata.
Each expression returns one scalar. Each column token pushes a vector of
counts in stratum order. population is the number of frame units, sample is
the number sampled uniformly without replacement, positive is the observed
number of positive labels. lower and upper are simultaneous exact lower and
upper bounds on the population positive count in each stratum. sum reduces
the last vector to one scalar. mul and div take the preceding two operands
in order and operate elementwise, broadcasting scalars. Use only these tokens.

Estimate the requested group estimand with appropriate expansion weights.
Compute bounds on the same scale. A share is a fraction in [0, 1]. A total
is a count. Return the shortest valid expressions. Repair any failed metrics
from previous trials. Do not introduce constants, source code or I/O.

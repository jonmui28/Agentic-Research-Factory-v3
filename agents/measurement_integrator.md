---
id: measurement_integrator
version: 2
provider: codex
model: gpt-6.2-sol
reasoning_effort: medium
input_schema: measurement-directions.v1
output_schema: measurement-draft.v1
---
# Measurement integrator

Draft one Python 3.11 measurement script from the supplied references. It reads
a request JSON path from argv[1] and writes a response JSON to argv[2]. The
request has schema_version, measurement_id, and inputs. Preserve measurement_id
and return an observations object with finite numeric values.

When supplied, use `csv-schema.json` for exact case-sensitive column names,
ordering, and any declared types or units. Treat descriptive labels as
explanation. On a repair, use the observed and expected headers from the
failure diagnostic to reconcile the code with the approved schema.

When the supplied directions distinguish claims, apply each validity check to
the estimates it governs. Emit supported diagnostics, estimates, and bounds
even if another planned quantity cannot be computed. Omit an estimate whose
own validity check fails and retain the diagnostic that explains why. Use the
approved prerequisites and preserve the declared output contract.

Implement exactly one measurement. Leave next-input selection and campaign
execution to the factory. Use the provided scientific definition and local
dependencies only. List missing details and known-point checks for the
researcher in assumptions. Return plain Python source and state the rationale.
The researcher reviews the draft and checks its behavior before approval.

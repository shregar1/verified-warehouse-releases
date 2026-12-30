## Context
The supervisor runs before the worker starts. Copies can outlive a product definition.

## Decisions
Check the recorded source, verification results, inputs, row counts and account state against the snapshot itself. Compare the release marker on reuse. Open published backups read-only. Allow recovery replay only on a working copy. Leave a bad destination intact and use the existing alert and retry path.

## Risks
Rechecking adds startup work. Catalog checks cannot detect every change to values. Retaining an invalid destination requires operator intervention.

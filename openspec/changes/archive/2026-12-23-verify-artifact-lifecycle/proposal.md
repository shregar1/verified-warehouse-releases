## Why
A previously verified artifact can disappear or become outdated under a new contract. A pinned reader also needs to remain compatible with the schema it pinned.

## What Changes
- Rebuild unavailable artifacts and artifacts with outdated verification evidence.
- Require physical artifact tables during publication.
- Sample pinned tables using their own columns.
- Serialize database handle open and close operations within a coordinator.
- Test abrupt exits around the publication commit and stressed reader sessions.

## Capabilities
### Modified Capabilities
- `verified-releases`: Verify physical availability and handle contract upgrades.

## Impact
Warehouse catalog lookup, reader sampling, and local regression tests.

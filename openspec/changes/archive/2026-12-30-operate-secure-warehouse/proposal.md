## Why
The coordinator recovers local transactions, but service restarts, backups and health checks depend on manual action.

## What Changes
- Supervise one secured local process with owner-only credentials and regular readiness checks.
- Make verified recovery copies while the writer is offline and retain a bounded history.
- Schedule the adversarial suite and document edge rollout prerequisites.

## Capabilities
### New Capabilities
- `warehouse-operations` covers supervision, recovery copies and CI.

### Modified Capabilities
None.

## Impact
A macOS user service, private data directory and GitHub Actions. No changes to public routing without an approved target and policy.

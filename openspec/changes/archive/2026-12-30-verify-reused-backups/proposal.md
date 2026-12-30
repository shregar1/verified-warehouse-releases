## Why
An empty directory can make the supervisor report a successful daily backup. A damaged snapshot could then be selected for recovery.

## What Changes
Recheck existing snapshots before reporting success and reject invalid release evidence or retained sessions.

## Capabilities
### Modified Capabilities
- `warehouse-operations` requires a usable snapshot on every backup check.

## Impact
Supervisor, local recovery procedure and tests. No live database migration.

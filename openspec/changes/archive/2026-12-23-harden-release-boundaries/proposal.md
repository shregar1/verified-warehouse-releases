## Why
The publication API accepts a base and manifest independently, so a caller can accidentally relabel a stale candidate. Zero scale also permits a schema-only demo.

## What Changes
- Bind the base release ID to an immutable candidate when the builder returns it.
- Reject nonpositive and nonfinite scales before connecting.
- Exercise concurrent publishers and rollback after a failure during publication.

## Capabilities
### Modified Capabilities
- `verified-releases`: Specify candidate binding and reject invalid scale factors.

## Impact
Warehouse API, demo callers, and local regression tests.

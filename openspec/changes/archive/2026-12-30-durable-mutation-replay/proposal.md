## Why
A lost response can cause a client to repeat an expensive refresh.

## What Changes
Replay successful keyed results for 24 hours and reject conflicting retries.

## Capabilities
### Modified Capabilities
- `warehouse-operations` adds retry protection for refresh.

## Impact
The API advertises replay through Idempotency-Replayed and persists retry information.

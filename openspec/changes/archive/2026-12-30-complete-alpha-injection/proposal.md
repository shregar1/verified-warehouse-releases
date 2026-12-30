## Why
Alpha needs consistent dependency wiring across the API. Shared admission limits and per-request repository overrides must survive the change.

## What Changes
Route service selection, middleware assembly, exception translation and response DTO selection through explicit dependencies and factories. Allow multiple services per orchestrator.

## Capabilities
### Modified Capabilities
- `warehouse-operations` defines dependency resolution and lifecycle guarantees.

## Impact
Alpha only. Existing API and storage contracts remain stable.

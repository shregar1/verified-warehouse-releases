## Why
The refresh investigation used a temporary adapter to another repository. Alpha needs a reproducible way to check which products a release rebuilds.

## What Changes
- Add a standalone make target for isolated, seeded API journeys and run it in CI.
- Report failures, replay seed and route coverage.
- Add an opt-in adversarial batch with concurrent recovery tests and saved results.

## Capabilities
### New Capabilities
- `warehouse-simulation` checks API behavior across successive releases.

### Modified Capabilities
None.

## Impact
Development tools, documentation and CI only. Uses the existing FastAPI test client and DuckDB.

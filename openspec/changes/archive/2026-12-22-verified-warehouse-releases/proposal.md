## Why
Concurrent squads can finish correct builds whose inputs have since been superseded. Readers need a consistent verified release.

## What Changes
- Build TPC-H products in dependency order with independent squads running concurrently.
- Verify product contracts and atomically publish a complete manifest.
- Demonstrate stale publication rejection and rebuild, with automated recovery tests.

## Capabilities
### New Capabilities
- `verified-releases`: Versioned products, contract verification, fenced publication, and pinned reads.

## Impact
Local Python and DuckDB demo, tests, and a four-page design note.

## Why
Tests currently share a flat namespace. HTTP requests and positional storage values cross layers unchanged.
## What Changes
Mirror source packages under tests and add separate command and persistence contracts.
## Capabilities
### Modified Capabilities
- `release-api` keeps the existing wire contract while separating internal types.
## Impact
Test module paths change. All ten routes and both database schemas remain compatible.

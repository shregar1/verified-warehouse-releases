## Why
A local proxy can expose an unprotected warehouse. Operators need to manage users without sharing credentials or granting readers write access.

## What Changes
- **BREAKING** Require credentials even on loopback, limit the original token to reads and expose only liveness publicly.
- Add operator-provisioned users and expiring, revocable bearer sessions.
- Bound request traffic, suppress exception details and prevent caching.

## Capabilities
### New Capabilities
- `warehouse-access` covers origin safeguards and user authentication for the pending release API.

### Modified Capabilities
None in the archived baseline. Update the pending release-api and simulation changes for compatibility.

## Impact
Server startup, a local authentication store, tests, simulation and operator instructions.

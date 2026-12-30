## Why
Alpha grew from a flat demo. The Lattice Pi scaffold has a layered request path but predates the current warehouse API.
## What Changes
Port the scaffold's controller registration, DTO conventions and package boundaries to Alpha. Move persistence, orchestration, configuration, middleware and tests into packages. Preserve imports, commands, endpoint contracts, database files and recovery behavior.
## Capabilities
### Modified Capabilities
- warehouse-operations: support a layered application and the existing command line entry points.
## Impact
Application packages, tests, local scripts and deployment instructions. No new runtime services or changes to stored data.

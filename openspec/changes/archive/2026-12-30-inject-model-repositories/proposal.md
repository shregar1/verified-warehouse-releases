## Why

Direct model construction across services and middleware makes it difficult to substitute a repository consistently for an application or simulation.

## What Changes
- Resolve an orchestrator for every controller and inject the corresponding application service.

- Resolve each domain model class through a model factory and inject it into a dedicated repository.
- Share warehouse dependencies across planning, publication and the API.

## Capabilities

### Modified Capabilities

- `warehouse-operations` gains model and repository dependency resolution.

## Impact

Changes internal composition and tests. Existing databases, routes and command-line entry points remain compatible.

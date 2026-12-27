## MODIFIED Requirements

### Requirement: Test operational quotas
Every supported production entry point MUST enforce release policy, and preflight MUST demonstrate shared quota enforcement when a shared quota store is configured.

#### Scenario: Limited Redis permissions
- **WHEN** a configured quota service can run a constant script but cannot charge a budget
- **THEN** preflight fails even if worker-local limits are available

### Requirement: Writable dependencies
The service SHALL verify write permission on the access-log database when one is configured and SHALL bound every readiness probe, the warehouse probe included.

#### Scenario: Writable dependencies
- **WHEN** the runtime role only has read access
- **THEN** readiness fails while liveness succeeds

## REMOVED Requirements

### Requirement: Bound optional dependencies
**Reason**: The document scanner is deleted with the upload slice, so the scanning half of the requirement and its only scenario no longer apply.
**Migration**: The policy half continues unchanged as the requirement "Bound policy reads".

## ADDED Requirements

### Requirement: Bound policy reads
Configured policy reads SHALL complete or fail within bounded time and policy refresh intervals SHALL allow healthy reads to stay fresh.

#### Scenario: Policy store stalls
- **WHEN** the block list store stops answering during a refresh
- **THEN** the refresh fails within its time limit and readiness fails once the last successful block list is older than the allowed age

### Requirement: Start without the warehouse
The application factory SHALL open no database while it builds the application, and SHALL be able to build an application without the warehouse for tests and tools.

#### Scenario: Application is built
- **WHEN** the factory returns an application whose lifespan has not started
- **THEN** no DuckDB file, lock file or connection exists

#### Scenario: Warehouse is switched off
- **WHEN** the application is built without the warehouse
- **THEN** warehouse operations answer 503 and every other route behaves as before

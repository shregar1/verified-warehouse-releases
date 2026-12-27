## MODIFIED Requirements

### Requirement: Operate and recover
Operators SHALL have diagnostics, backup and restoration procedures for the warehouse database and for the access logs.

#### Scenario: Operate and recover
- **WHEN** an interrupted run leaves staged artifacts behind
- **THEN** operators can find the run in the journal as failed and the next prune removes its artifacts

## REMOVED Requirements

### Requirement: Isolate recovery targets
**Reason**: The binding between a PostgreSQL database and an object storage bucket, and the upload reservations it protected, are deleted with the upload slice.
**Migration**: None for data. Backup and restoration of the warehouse database are specified in `warehouse-operations`, and the exclusive ownership rule in `verified-releases` keeps a restored copy from being written by two coordinators.

## ADDED Requirements

### Requirement: Activate with the warehouse
The deployed service release SHALL be activated only after the coordinator reports ready, within an activation window that the operator can extend, and a rollback SHALL check that the previous build can open the catalog.

#### Scenario: First release takes long
- **WHEN** the coordinator builds its first warehouse release during activation
- **THEN** activation waits for readiness up to the configured window instead of a fixed minute

#### Scenario: Previous build cannot open the catalog
- **WHEN** a rollback targets a build that is not compatible with the migrated catalog
- **THEN** the release controller stops before it starts that build and names the restoration step

## ADDED Requirements

### Requirement: Nested FastAPI providers
Alpha SHALL expose nested controller and keyed dependency declarations to FastAPI.

#### Scenario: A request-scoped provider yields a service
- **WHEN** consumers use the same dependency during a request
- **THEN** FastAPI shares the yielded service and finalizes it once even if the handler raises

### Requirement: Parallel refresh safety
The owner SHALL allow two independent squad requests to build concurrently and preserve atomic release visibility.

#### Scenario: Sibling builds race
- **WHEN** Sales and Fulfillment finish against the same base
- **THEN** only one candidate publishes, the other receives a conflict and can retry from the winning manifest without losing its changes

### Requirement: Local coverage
The project SHALL enforce at least 90 percent statement coverage for runtime Python modules.

#### Scenario: Coverage drops
- **WHEN** the measured suite covers less than 90 percent
- **THEN** make coverage fails

### Requirement: Catalog and monitor integrity
Alpha SHALL distinguish initial startup from an unavailable published manifest and reject inconsistent health evidence.

#### Scenario: Stored release is missing
- **WHEN** the active pointer cannot resolve a valid manifest
- **THEN** access and pruning fail before retiring artifacts

#### Scenario: Readiness evidence is incomplete
- **WHEN** the service omits its transaction identifier or the supervisor reports a failed backup
- **THEN** the affected probe fails

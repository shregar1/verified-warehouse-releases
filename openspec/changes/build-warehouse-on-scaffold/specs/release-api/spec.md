## Purpose

Lets people and external agents read verified warehouse releases and start and follow release runs over the authenticated HTTP API of the coordinator.

## ADDED Requirements

### Requirement: Pinned reads over HTTP
The API SHALL answer every product read from exactly one warehouse release and SHALL name that release, its artifact and its row count in the response.

#### Scenario: Product is read
- **WHEN** a permitted caller reads a declared product
- **THEN** the response carries rows, columns, the row count, the artifact and the release, all taken from one release

#### Scenario: Release publishes during a read
- **WHEN** a new release is published and pruned while a read is in progress
- **THEN** the read completes against the release it pinned

#### Scenario: Named release is no longer retained
- **WHEN** a caller names a release that prune has retired
- **THEN** the API answers 404

#### Scenario: Product is not in the release
- **WHEN** a caller reads an unknown product or a declared product that the release lacks
- **THEN** the API answers 404

#### Scenario: No release yet
- **WHEN** the coordinator has not published a release or is not active
- **THEN** warehouse reads answer 503

#### Scenario: Window is exceeded
- **WHEN** the offset plus the limit of a read exceeds 10,000 rows
- **THEN** the API answers 422 and reads nothing

### Requirement: Stable row values and bounded reads
A product read SHALL return values that JSON can carry without loss of precision, and SHALL run under a fixed time limit.

#### Scenario: Decimal and date values
- **WHEN** a product row holds a decimal, a date and a NULL
- **THEN** the response carries the decimal as a string, the date in ISO 8601 form and the NULL as null

#### Scenario: A read that takes too long
- **WHEN** a product read exceeds the read time limit
- **THEN** the read is interrupted, the API answers 503 with a fixed message and later reads still work

### Requirement: Asynchronous release runs
Starting a release run SHALL answer 202 with a run identifier before anything is built, and the caller SHALL follow the run by polling its status.

#### Scenario: Run is accepted
- **WHEN** a permitted caller starts a run for products it may refresh
- **THEN** the API answers 202 with a run in status RUNNING that is already recorded in the journal

#### Scenario: Run is followed to its end
- **WHEN** the caller reads the run after it finished
- **THEN** the status is PUBLISHED with the new release, UNCHANGED, or FAILED with an error code

#### Scenario: Nothing needs building
- **WHEN** every declared product is current and no rebuild is forced
- **THEN** the run ends UNCHANGED and no release is published

### Requirement: One release run at a time
The API SHALL refuse a release run with 409, before it builds anything, while another release run is unfinished.

#### Scenario: Overlapping run
- **WHEN** a second run is requested while one is running
- **THEN** the API answers 409 and the journal gains no row

### Requirement: Idempotent run creation
A repeated run request that carries the same request identifier and the same body SHALL return the first run, and the same identifier with a different body SHALL be refused with 409.

#### Scenario: Request is repeated
- **WHEN** a caller repeats a run request after a lost response
- **THEN** the API answers with the run it created the first time and starts nothing

#### Scenario: Identifier is reused
- **WHEN** a caller sends a known request identifier with other products
- **THEN** the API answers 409

### Requirement: Squad scoped runs
The API MUST accept a release run only for products that the caller's squad owns, unless the caller is an administrator acting without an agent, and MUST hide runs the caller may not see.

#### Scenario: Product of another squad
- **WHEN** an engineer or a builder agent requests a product that another squad owns
- **THEN** the API answers 403 and records no run

#### Scenario: Forced rebuild
- **WHEN** a caller who is not an administrator, or any caller acting through an agent, asks for a forced rebuild
- **THEN** the API answers 403

#### Scenario: Run of another squad
- **WHEN** a caller reads a run that belongs to another squad
- **THEN** the API answers 404

### Requirement: Access control
Every warehouse operation MUST require a valid access token of a permitted user type and MUST check the caller's permission before it reads the request body.

#### Scenario: Missing credentials
- **WHEN** a request carries no access token
- **THEN** the API answers 401

#### Scenario: Analyst starts a run
- **WHEN** an analyst or the analyst agent calls a run operation
- **THEN** the API answers 403

#### Scenario: Oversized body
- **WHEN** an unauthorized caller sends a run request with a body over the limit
- **THEN** the API answers 413, 401 or 403 without reading the body

### Requirement: Maintenance over HTTP
An administrator SHALL be able to start pruning, a backup or an integrity check as a run, and no agent SHALL be able to.

#### Scenario: Administrator starts a prune
- **WHEN** an administrator requests a prune
- **THEN** the API answers 202 and the run ends SUCCEEDED or FAILED

#### Scenario: Agent requests maintenance
- **WHEN** a request for maintenance carries agent headers
- **THEN** the API answers 403

### Requirement: Scaffold conventions
Each warehouse operation SHALL be declared as an API definition with its own controller, orchestrator, service and request DTO, SHALL answer with the response envelope, and SHALL return only fixed error messages.

#### Scenario: Simulation coverage
- **WHEN** the strict simulation runs
- **THEN** every warehouse operation is exercised by at least one journey and an agent journey sends the three agent headers

#### Scenario: Engine error
- **WHEN** a run fails inside DuckDB
- **THEN** the response shows an error code and no SQL text, row value or engine message

# warehouse-operations Specification

## Purpose

Recover the verified release and account state after process failures and detect service degradation.

## Requirements

### Requirement: Supervised service
The local service SHALL run a single loopback server and regularly verify liveness, authenticated reads and anonymous rejection.

#### Scenario: Child exits
- **WHEN** a running server dies
- **THEN** the supervisor records the failure and starts a replacement with the same data

### Requirement: Recovery copy
The supervisor SHALL create a private, verified backup before first service and daily thereafter with the writer stopped.

#### Scenario: Incomplete backup
- **WHEN** a copy fails verification
- **THEN** older verified backups stay intact and the fault is reported

### Requirement: Scheduled validation
The CI workflow SHALL run make adversarial nightly and retain test results.

#### Scenario: Simulation fails
- **WHEN** an adversarial stage fails
- **THEN** the workflow reports failure and attempts to save diagnostics

### Requirement: Validate recovery copies on reuse
The supervisor SHALL check the release marker, stored verification results, source, recorded input references, row counts and absence of restored sessions before accepting an existing daily snapshot. Failed checks SHALL preserve the snapshot and report failure.

#### Scenario: Incomplete daily directory
- **WHEN** today's folder exists without a complete recovery copy
- **THEN** the backup check fails and leaves earlier copies intact

#### Scenario: Same-day restart
- **WHEN** the worker restarts after an additional release
- **THEN** a valid snapshot for today is checked read-only against its own recorded release and retained

### Requirement: Traceable local refresh
The service SHALL return a request ID and correlate access, API, build, verification and publication logs without logging credentials or bodies. A paired local Swagger session SHALL be able to submit a selected refresh.
#### Scenario: Selected product
- **WHEN** an operator refreshes the monthly summary against a current release
- **THEN** logs distinguish its build from reuse of the other three products under the same request ID
#### Scenario: Failed verification
- **WHEN** verification fails
- **THEN** the service logs the failing stage, retains the previous release and allows retry

### Requirement: Layered application compatibility
The coordinator SHALL use the Lattice Pi controller, service, repository and application boundaries while keeping the existing ten HTTP operations, scripts and on-disk formats.
#### Scenario: Existing installation
- **WHEN** the new entry point opens a valid existing warehouse and account database
- **THEN** the active release, artifact identities and authorized accounts remain usable without a rebuild
#### Scenario: Local validation
- **WHEN** the operator runs make adversarial
- **THEN** all migrated tests are discovered and all ten operations are exercised

### Requirement: Repository dependency resolution
Each domain model SHALL have a repository provided through a repository dependency with its model class resolved through a model dependency and model factory.

#### Scenario: Scoped substitution
- **WHEN** a caller supplies an alternate model class for a warehouse
- **THEN** its repository uses that class and independently constructed warehouses retain their defaults

#### Scenario: Shared construction
- **WHEN** an API serves an existing warehouse
- **THEN** it shares the warehouse product definitions and preserves application-scoped security controls

### Requirement: Request orchestration
Each API controller SHALL invoke a request-scoped orchestrator that receives an application-scoped service through dependency injection. The controller SHALL retain ownership of the HTTP response and exception mapping.

#### Scenario: Concurrent refresh requests
- **WHEN** two requests resolve refresh orchestrators in the same application
- **THEN** they share one service admission lock and budget and retain separate request traces

### Requirement: Request-local repository resolution
The application SHALL resolve model classes and repositories on first use within each request and reuse them across that request's worker contexts.

#### Scenario: Refresh
- **WHEN** an operator refreshes one product
- **THEN** repository and model factory calls share its request URN and application-wide admission and transaction controls remain shared

#### Scenario: Isolation
- **WHEN** concurrent requests use the same repository key
- **THEN** each receives a separate repository and its own dependency overrides and trace context

### Requirement: Client reference ID
Every HTTP API request SHALL carry exactly one valid X-Reference-ID. Service logs SHALL identify their module and include the client reference and server transaction URN.

#### Scenario: Missing or invalid client reference
- **WHEN** the ID is missing, repeated, empty or malformed
- **THEN** middleware returns HTTP 400 before executing the operation

#### Scenario: Accepted client reference
- **WHEN** the ID is valid
- **THEN** request state, downstream layers, logs and response headers share the client reference while the server generates its own transaction URN

#### Scenario: Correlation metadata
- **WHEN** a client supplies a verified X-Device-Fingerprint and optionally Idempotency-Key
- **THEN** state retains the verified device ID and optional retry key, logs use keyed digests, and X-Idempotency-Key is ignored

#### Scenario: Response headers
- **WHEN** a request succeeds or fails
- **THEN** X-Transaction-ID and X-Transaction-URN carry the server transaction ID and X-Reference-ID and X-Reference-URN carry the validated reference or an empty value

### Requirement: Durable refresh replay
The server SHALL replay successful refresh results for 24 hours for the same authenticated scope, target, Idempotency-Key and payload, preserving fresh request correlation.

#### Scenario: Retry after success
- **WHEN** a matching request arrives within the replay window
- **THEN** the server returns the original result with Idempotency-Replayed set to true without repeating the write

#### Scenario: Conflict
- **WHEN** the key is in progress or the payload differs within the window
- **THEN** the server returns HTTP 409

#### Scenario: Failed attempt
- **WHEN** a write failed before commit
- **THEN** a retry may attempt the operation again

### Requirement: Production safeguards
The service SHALL protect sensitive correlation fields in logs and isolate replay by caller.
Monitor readiness, rotate service logs and check operator isolation.

#### Scenario: Request logging
- **WHEN** a caller supplies a device fingerprint and idempotency key
- **THEN** log records use keyed digests and the original request state is available to business logic

#### Scenario: Separate callers
- **WHEN** two identities present the same idempotency key
- **THEN** neither identity receives the other identity's replay

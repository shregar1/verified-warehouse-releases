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

### Requirement: Alpha entry points
Alpha SHALL keep only main.py, app.py and startup.py as root Python files.

#### Scenario: Starting Alpha
- **WHEN** main.py constructs app.Application with the warehouse and configured credentials
- **THEN** the FastAPI application exposes the existing ten operations and preserves their schemas

#### Scenario: Running tools
- **WHEN** an operator runs scripts.demo or scripts.design_note as a Python module
- **THEN** each tool runs without legacy root modules

### Requirement: Alpha tenant and role logs
Alpha SHALL populate tenant_urn from user_urn and user_type_code from the verified role for authenticated users.

#### Scenario: Authentication succeeds
- **WHEN** an operator authenticates
- **THEN** subsequent shared logs include the verified tenant and role under the original request URN

#### Scenario: Log field selection
- **WHEN** a stage emits a log
- **THEN** use urn and reference_urn without binding any field ending in _id

### Requirement: Inherited layer context
Factory, service, exception, dependency, decorator, model, repository, configuration, middleware and constant implementations SHALL inherit their named layer and ILayer.

#### Scenario: A stored row is used during a request
- **WHEN** its storage URN differs from the request URN
- **THEN** preserve both the stored identifier and the independent request log context

### Requirement: Package boundaries and conventions
Every Python package SHALL expose its local interface through __init__.py and define it in abstraction.py. Nested interfaces SHALL inherit their immediate parent interface.

#### Scenario: Checking an import block
- **WHEN** a Python source file is checked
- **THEN** require direct imports followed by standard-library from imports, third-party from imports and local from imports in sorted groups separated by blank lines

### Requirement: Request routing rules
The architecture rules SHALL document the responsibility of each layer and the mandatory inbound and outbound paths.

#### Scenario: Adding a use case
- **WHEN** a developer adds an endpoint
- **THEN** dispatch through middleware, controller validation, orchestration and services, restrict database operations to repositories using models, and return through the controller and middleware

### Requirement: Enforced request boundaries
Middleware SHALL reach repositories through services. Controllers SHALL own endpoint responses. Database statements in request processing SHALL run in repositories.

#### Scenario: Processing a protected operation
- **WHEN** a middleware policy or audit needs persisted information
- **THEN** the middleware calls a service which accesses the repository

#### Scenario: Completing an endpoint
- **WHEN** orchestration completes
- **THEN** the controller returns the public response without consulting storage directly

### Requirement: Declared operations and agent access
Business controllers SHALL use @api with an APIDTO. APIDefinitionDTO SHALL validate enabled operations. Agent tools SHALL require explicit permission.

#### Scenario: Duplicate operation
- **WHEN** two enabled definitions have the same operation ID or method and path
- **THEN** application assembly fails

#### Scenario: Disabled agent access
- **WHEN** a caller requests an operation without a permitted agent action
- **THEN** the operation is unavailable as an MCP tool

### Requirement: Factory-backed dependency resolution
Alpha SHALL resolve models, repositories, services, orchestrators, middleware, controller exceptions and response DTO classes through explicit dependency and factory pairs.

#### Scenario: Multiple services
- **WHEN** an orchestrator declares several services
- **THEN** each input is resolved through its service dependency with per-application overrides and supplied in declaration order

#### Scenario: Request isolation
- **WHEN** two requests execute the same operation
- **THEN** their orchestrators and repository instances are independent while shared budgets remain effective

#### Scenario: Public contract
- **WHEN** handlers return data or raise application errors
- **THEN** the response schema, safe status mapping and correlation headers remain stable

### Requirement: Factory-owned middleware stack
Alpha SHALL assemble application middleware through MiddlewareFactory.

#### Scenario: Application startup
- **WHEN** the application initializes
- **THEN** the factory provides a fresh stack with request context before access checks and services bound to this application

### Requirement: Layer provider consistency
Each layer SHALL resolve DTO types through DTODependency and DTOFactory, utility providers through UtilityDependency and UtilityFactory, and custom exceptions through ExceptionDependency and ExceptionFactory. Middleware SHALL obtain services through ServiceDependency and ServiceFactory.

#### Scenario: Caller overrides
- **WHEN** an application overrides the DTO type or utility for a request
- **THEN** all participating layers use the resolved provider in that request and construct fresh payloads

#### Scenario: Error translation
- **WHEN** a business operation raises an application exception
- **THEN** the controller translates it to a fresh safe HTTP error with the same request correlation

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

### Requirement: Bounded HTTP overload and recovery
The worker SHALL bound active handlers independently from open sockets. It SHALL return a
correlated retryable refusal for a valid HTTP request when all handler slots are in use.

#### Scenario: Concurrent requests exceed available handlers
- **WHEN** every request slot is busy and a verified client submits another HTTP request
- **THEN** the worker replies with 503 and a retry interval before dispatching the operation
- **AND** the slots become available again on completion, failure or cancellation

#### Scenario: Connection pressure
- **WHEN** another socket arrives at the connection limit
- **THEN** the worker closes the new socket and existing connections remain usable

#### Scenario: Isolated capacity measurement
- **WHEN** the local benchmark runs without an explicit server port
- **THEN** each step uses a disposable loopback worker and fresh device credentials
- **AND** the benchmark separates successful latency from rejections, checks recovery and reports a failing step when no reads succeed

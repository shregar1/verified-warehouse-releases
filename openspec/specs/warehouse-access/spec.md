# warehouse-access Specification

## Purpose

Protect the warehouse origin and grant named users only the access their role requires.

## Requirements

### Requirement: Origin access
The server SHALL reject missing reader configuration and identical role credentials. Only health and login SHALL be public. Only operators SHALL refresh or manage accounts.

#### Scenario: Reader attempts a write
- **WHEN** a reader requests a refresh or creates an account
- **THEN** the server returns 403 before the work starts

### Requirement: User sessions
The server SHALL store salted password verifiers and session digests and support provisioning, login, identity, logout and account removal.

#### Scenario: Session ends
- **WHEN** a user logs out, expires or is removed
- **THEN** the affected session no longer authorizes requests

### Requirement: Bounded and private responses
The server SHALL limit request sizes, product counts, traffic, logins and builds. It SHALL withhold exception details and health metadata and mark responses no-store.

#### Scenario: Excessive traffic
- **WHEN** a client exceeds a rolling request budget
- **THEN** it receives 429 and a retry delay

### Requirement: Explicit origin policy
Every controller SHALL declare access. The origin SHALL apply peer and user restrictions, reject ambiguous framing and control characters, and set browser security headers even on errors.
#### Scenario: Protected request
- **WHEN** a peer or authenticated account is denied
- **THEN** no controller work runs and the request has a traceable rejection
#### Scenario: Transport
- **WHEN** the connection uses HTTPS
- **THEN** the response includes strict transport security

### Requirement: Extended origin controls
The coordinator SHALL require TLS on non-loopback binds, validate configured signed identities and encrypted bodies, and enforce configured Redis quotas, MongoDB blocks and PostgreSQL request auditing before dispatch.
#### Scenario: Unavailable policy
- **WHEN** a configured security store cannot admit a request
- **THEN** the protected operation does not run
#### Scenario: Local compatibility
- **WHEN** external integrations are unset on loopback
- **THEN** existing local sessions and all ten routes remain usable

### Requirement: Inherited layer tracing
The abstract layer SHALL bind one server-generated request URN to Loguru and propagate the URN and parent operation through nested calls and workers.
#### Scenario: Two simultaneous requests
- **WHEN** service calls overlap
- **THEN** each request keeps a distinct URN across controller, service and storage events
#### Scenario: Failed operation
- **WHEN** an instrumented step raises
- **THEN** its start and completion identify the parent and the completion reports the exception type without credentials

### Requirement: Persistent record fields
Every persistent Alpha record SHALL carry a UUID urn, created_at, updated_at, is_deleted and JSON metadata independently of any request URN.
#### Scenario: Existing records
- **WHEN** the store is upgraded again
- **THEN** existing IDs and record URNs are preserved and public product samples keep their original columns

### Requirement: User type lookup
SQLite SHALL seed reader and operator in user_type_lk and link each local user by a non-null users.user_type_id foreign key to user_type_lk.id.
#### Scenario: Account upgrade
- **WHEN** a legacy database with role codes is opened
- **THEN** the migration retains numeric IDs, roles, verifiers and active session relationships

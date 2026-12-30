## ADDED Requirements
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

## ADDED Requirements

### Requirement: Production safeguards
The service SHALL protect sensitive correlation fields in logs and isolate replay by caller.
Monitor readiness, rotate service logs and check operator isolation.

#### Scenario: Request logging
- **WHEN** a caller supplies a device fingerprint and idempotency key
- **THEN** log records use keyed digests and the original request state is available to business logic

#### Scenario: Separate callers
- **WHEN** two identities present the same idempotency key
- **THEN** neither identity receives the other identity's replay

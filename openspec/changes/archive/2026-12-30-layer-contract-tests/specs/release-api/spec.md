## ADDED Requirements

### Requirement: Layer-specific contracts
Alpha SHALL separate transport requests from service commands and storage records while retaining the ten existing API operations.

#### Scenario: Creating an account
- **WHEN** the service stores an account
- **THEN** the repository receives a salt and verifier without the plaintext password

#### Scenario: Refresh retry
- **WHEN** the orchestrator returns a replayed result
- **THEN** the controller sets replay status on the response without exposing internal fields in data

#### Scenario: Discovering layer tests
- **WHEN** the suite is run from the repository root
- **THEN** test modules mirror source packages and each contains one test class

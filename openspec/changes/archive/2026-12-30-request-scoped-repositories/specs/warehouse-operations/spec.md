## ADDED Requirements

### Requirement: Request-local repository resolution
The application SHALL resolve model classes and repositories on first use within each request and reuse them across that request's worker contexts.

#### Scenario: Refresh
- **WHEN** an operator refreshes one product
- **THEN** repository and model factory calls share its request URN and application-wide admission and transaction controls remain shared

#### Scenario: Isolation
- **WHEN** concurrent requests use the same repository key
- **THEN** each receives a separate repository and its own dependency overrides and trace context

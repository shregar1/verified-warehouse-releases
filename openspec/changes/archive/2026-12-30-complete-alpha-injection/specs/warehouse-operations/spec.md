## ADDED Requirements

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

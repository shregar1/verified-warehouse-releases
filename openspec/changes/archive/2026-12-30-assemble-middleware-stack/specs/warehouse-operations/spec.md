## ADDED Requirements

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

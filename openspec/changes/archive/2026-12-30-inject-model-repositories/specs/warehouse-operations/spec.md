## ADDED Requirements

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

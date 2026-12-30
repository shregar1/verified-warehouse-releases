## ADDED Requirements
### Requirement: Traceable local refresh
The service SHALL return a request ID and correlate access, API, build, verification and publication logs without logging credentials or bodies. A paired local Swagger session SHALL be able to submit a selected refresh.
#### Scenario: Selected product
- **WHEN** an operator refreshes the monthly summary against a current release
- **THEN** logs distinguish its build from reuse of the other three products under the same request ID
#### Scenario: Failed verification
- **WHEN** verification fails
- **THEN** the service logs the failing stage, retains the previous release and allows retry

# warehouse-simulation Specification

## Purpose

Exercise warehouse requests across releases with reproducible inputs in an isolated environment.

## Requirements

### Requirement: Isolated replay
The simulation SHALL run from Alpha with `make simulation`, print its seed and use a disposable warehouse.

#### Scenario: Replay a run
- **WHEN** a developer supplies the same SIMULATION_SEED twice
- **THEN** both runs issue the same generated refresh targets without touching the demo database

### Requirement: Release checks
The simulation SHALL check all ten API operations, including user sessions and role enforcement, rejected requests, contract upgrades and the exact set of changed artifacts after each refresh.

#### Scenario: Upgrade followed by repeat
- **WHEN** a monthly refresh upgrades legacy contracts and runs again
- **THEN** all four artifacts change first and only the monthly summary changes next

#### Scenario: Rejection
- **WHEN** an invalid request returns 422
- **THEN** the active release must remain unchanged

#### Scenario: Failed expectation
- **WHEN** an observed result differs from the expectation
- **THEN** the command identifies the failing case and exits nonzero

### Requirement: Adversarial batch
The project SHALL provide `make adversarial` to run the repository tests, a concurrency and recovery exercise, and 100 isolated simulations with distinct seeds. Each run SHALL retain evidence and return nonzero for any failed stage.

#### Scenario: Reproducible batch
- **WHEN** the command runs
- **THEN** seeds 1 through 100 each have a log and CSV result, and the run checks unique request sequences and coverage of all product subsets

#### Scenario: Failure during competing requests
- **WHEN** a staged build fails while readers, conflicting refreshes and invalid requests arrive
- **THEN** reads stay consistent, conflicts return 409, invalid requests return 422, and the prior release survives

#### Scenario: Recovery
- **WHEN** the refresh is retried and readers overlap subsequent publications
- **THEN** every report belongs to a complete release and the last report survives reopening DuckDB

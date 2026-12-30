## Purpose
Recover the verified release and account state after process failures and detect service degradation.

## ADDED Requirements

### Requirement: Supervised service
The local service SHALL run a single loopback server and regularly verify liveness, authenticated reads and anonymous rejection.

#### Scenario: Child exits
- **WHEN** a running server dies
- **THEN** the supervisor records the failure and starts a replacement with the same data

### Requirement: Recovery copy
The supervisor SHALL create a private, verified backup before first service and daily thereafter with the writer stopped.

#### Scenario: Incomplete backup
- **WHEN** a copy fails verification
- **THEN** older verified backups stay intact and the fault is reported

### Requirement: Scheduled validation
The CI workflow SHALL run make adversarial nightly and retain test results.

#### Scenario: Simulation fails
- **WHEN** an adversarial stage fails
- **THEN** the workflow reports failure and attempts to save diagnostics

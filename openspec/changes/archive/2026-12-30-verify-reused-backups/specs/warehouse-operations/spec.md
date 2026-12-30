## ADDED Requirements

### Requirement: Validate recovery copies on reuse
The supervisor SHALL check the release marker, stored verification results, source, recorded input references, row counts and absence of restored sessions before accepting an existing daily snapshot. Failed checks SHALL preserve the snapshot and report failure.

#### Scenario: Incomplete daily directory
- **WHEN** today's folder exists without a complete recovery copy
- **THEN** the backup check fails and leaves earlier copies intact

#### Scenario: Same-day restart
- **WHEN** the worker restarts after an additional release
- **THEN** a valid snapshot for today is checked read-only against its own recorded release and retained

## MODIFIED Requirements

### Requirement: Verified atomic releases
The system SHALL publish a complete manifest only when every artifact table exists, every artifact passed its contract for the source snapshot and all artifact dependencies match the manifest.

#### Scenario: Contract mismatch
- **WHEN** reconciliation of a staged product fails
- **THEN** the active release stays available and unchanged

#### Scenario: Reader pins a release
- **WHEN** a new release publishes during a reader session
- **THEN** that session continues resolving all products against its pinned release and the schema of its pinned artifacts

#### Scenario: A verified table disappears before publication
- **WHEN** verification evidence exists but its artifact table is missing
- **THEN** publication fails and the active release remains unchanged

#### Scenario: A contract is upgraded
- **WHEN** a normal build would reuse an artifact verified under an older contract
- **THEN** it rebuilds that artifact and its descendants before publication

#### Scenario: Process dies around publication commit
- **WHEN** the process exits abruptly before or immediately after commit
- **THEN** reopening returns the old complete release or the new complete release respectively

#### Scenario: Readers open and close sessions under concurrent publication
- **WHEN** concurrent reader sessions open and close database handles within one coordinator
- **THEN** they read complete pinned releases while ready SQL work continues in parallel

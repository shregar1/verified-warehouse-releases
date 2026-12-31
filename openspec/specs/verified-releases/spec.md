# verified-releases Specification

## Purpose

Keep TPC-H products consistent and readable while squads build, verify, and publish dependent versions concurrently.

## Requirements

### Requirement: Verified atomic releases
The system SHALL publish a complete manifest only when every artifact table exists, every artifact passed the contract of its product's current definition for the source snapshot, and all artifact dependencies match the manifest.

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

#### Scenario: A product definition changes
- **WHEN** a product's query, reference query, grain, or dependencies are edited and nothing else is done
- **THEN** its contract differs from the one its artifact was verified under, so a normal build rebuilds that artifact and its descendants before publication

#### Scenario: Process dies around publication commit
- **WHEN** the process exits abruptly before or immediately after commit
- **THEN** reopening returns the old complete release or the new complete release respectively

#### Scenario: Readers open and close sessions under concurrent publication
- **WHEN** reader sessions open, read, and are discarded within one coordinator while other squads build and publish
- **THEN** they read complete pinned releases while ready SQL work continues in parallel

#### Scenario: Readers acquire pins while a writer waits
- **WHEN** several readers look up the active manifest and a publisher or cleanup operation acquires the entry gate
- **THEN** the existing lookups can finish concurrently, new lookups wait, and the writer proceeds when each lookup has registered its pin or unwound after an error
- **AND** every registered reader can still query its pinned artifacts after publication and cleanup

### Requirement: Stale publication recovery
The system SHALL bind each candidate to the base release used to build it, reject publication from a superseded base, and support rebuilding from the current manifest.

#### Scenario: Shared dependency changes after validation
- **WHEN** another release replaces a shared upstream after a downstream candidate has verified
- **THEN** the candidate is rejected and a rebuilt candidate using the current upstream can publish

#### Scenario: Build starts from a superseded base
- **WHEN** a candidate is built from a release that another release has already replaced
- **THEN** its publication is rejected as stale

#### Scenario: Build interrupts before publication
- **WHEN** a build interrupts before publication
- **THEN** the previous release remains readable and a retry can publish a verified release

#### Scenario: Two candidates publish concurrently
- **WHEN** two candidates built from the same base attempt to publish
- **THEN** exactly one publishes and the other is rejected as stale

### Requirement: Reproducible DuckDB demo
The system SHALL provide a one-command local demo using generated TPC-H data and concurrent ready squad workers. A coordinator SHALL reject a nonpositive or nonfinite scale factor, and an absent database path, before opening a database.

#### Scenario: Fresh workspace demo
- **WHEN** the reviewer runs the demo on a fresh database
- **THEN** the system generates TPC-H data at the chosen scale, SF1 unless another is given, publishes a verified release, shows stale rejection and recovery, and prunes unreachable artifact versions while its pinned session stays readable

#### Scenario: Invalid scale
- **WHEN** the configured scale is zero, negative, or nonfinite
- **THEN** initialization fails before opening the database

#### Scenario: Absent path
- **WHEN** a coordinator is created with no database path, for example from a setting that is not set or is empty
- **THEN** initialization fails without creating a database

### Requirement: Bounded storage
The system SHALL provide a prune operation that removes every artifact version that neither the active release nor a live reader session holds, with its verification record, and every release record but the active one. With pruning, database storage SHALL stop growing with the number of releases and restarts. A candidate whose artifact versions prune removed SHALL be refused publication.

#### Scenario: Reader session outlives its release
- **WHEN** newer releases publish during a reader session and prune then runs
- **THEN** the session still reads its pinned release

#### Scenario: Prune overtakes an unpublished candidate
- **WHEN** prune runs after a candidate has verified and before it publishes
- **THEN** the artifact versions that candidate created are removed, its publication is refused, and the active release is unchanged

#### Scenario: Nothing holds a version
- **WHEN** prune runs after a build is abandoned, and again after reader sessions are discarded
- **THEN** only the active release, its artifacts, and their verification records remain, and the active release stays readable

#### Scenario: A build fails
- **WHEN** a build fails after some of its products were verified, and prune then runs
- **THEN** the artifact versions that build created are removed

#### Scenario: A reader's request fails
- **WHEN** an error ends a request that held a reader session, a newer release publishes, and prune then runs
- **THEN** the artifact versions that only that session held are removed

#### Scenario: A table the coordinator did not create
- **WHEN** the database holds a table that is not an artifact version, whatever its name starts with
- **THEN** prune leaves it in place

#### Scenario: Repeated refreshes across restarts
- **WHEN** the coordinator restarts, refreshes, publishes, and prunes repeatedly
- **THEN** database storage stops growing after the first cycles

### Requirement: Exclusive database ownership
A coordinator SHALL hold its database file exclusively from start until it is closed. Another process that opens the file meanwhile SHALL fail without reading or changing it.

#### Scenario: Second process starts
- **WHEN** a second process opens a database file that a running coordinator holds
- **THEN** the second process fails with an error that names the lock

#### Scenario: Coordinator closes
- **WHEN** the coordinator is closed
- **THEN** another process can open the database file

### Requirement: Declared product changes
The system SHALL build and publish a release that contains exactly the currently declared products when products were added or removed since the base release.

#### Scenario: A product is removed
- **WHEN** a product in the base release is no longer declared
- **THEN** a normal build publishes a release without it

#### Scenario: A product is added
- **WHEN** a declared product is missing from the base release
- **THEN** a normal build verifies it and publishes a release that contains it

### Requirement: Restart without the generator
The system SHALL open a database that already holds its source snapshot without installing, loading, or downloading the TPC-H generator.

#### Scenario: Generator is unavailable
- **WHEN** a coordinator opens an existing database on a host where the TPC-H extension is not installed and cannot be downloaded
- **THEN** it starts and serves the active release

### Requirement: Operational events
The system SHALL report each build step, publication, and prune as an event through the standard logging facility.

#### Scenario: A build runs
- **WHEN** a build runs without a log hook of its own
- **THEN** the start and the verification of each product it builds are reported as events

#### Scenario: A release publishes
- **WHEN** a candidate publishes
- **THEN** an event names the new release and the release it replaced

#### Scenario: Prune completes
- **WHEN** prune completes
- **THEN** an event states how many artifact versions it removed

### Requirement: Unfinished transaction ends the coordinator
When an error or an interrupt stops the commit or the rollback that ends a transaction, the system SHALL log the failure and end the coordinator process with exit status 70 without closing the database, unless DuckDB aborts the process first. The next start SHALL recover a complete verified release if one was published before. When an error or an interrupt ends a transaction before its commit starts, the system SHALL roll it back, and the caller SHALL receive that error or interrupt.

#### Scenario: Commit fails
- **WHEN** the commit of any transaction fails
- **THEN** the coordinator logs the failure and its process exits with status 70 without closing the database

#### Scenario: Interrupt arrives during a commit
- **WHEN** an interrupt stops a commit, whether or not that commit was failing
- **THEN** the process exits with status 70 without closing the database

#### Scenario: Rollback fails
- **WHEN** a statement fails and the rollback that follows fails too
- **THEN** the process exits with status 70 without closing the database

#### Scenario: Restart after such an exit
- **WHEN** the coordinator starts again on that database, and a release was published before the exit
- **THEN** it serves a complete verified release, which is the last acknowledged one or the one whose publication was committing

#### Scenario: Interrupt arrives while a transaction starts
- **WHEN** an interrupt arrives while a transaction is starting, and leaves it open
- **THEN** a rollback follows, and the interrupt is what the caller receives

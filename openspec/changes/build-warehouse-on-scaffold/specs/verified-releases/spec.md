## MODIFIED Requirements

### Requirement: Verified atomic releases
The system SHALL publish a complete manifest only when every artifact table exists, every artifact passed its contract for the source snapshot, the digest of its product definition and the engine version, all artifact dependencies match the manifest, and the verifier of every artifact differs from its builder.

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
- **WHEN** concurrent reader sessions open and close within one coordinator
- **THEN** they read complete pinned releases while ready SQL work continues in parallel

#### Scenario: A product definition changes
- **WHEN** the dependencies, grain, query or reference query of a product change
- **THEN** its evidence stops being current and the next run rebuilds it and its descendants

#### Scenario: Engine version changes
- **WHEN** the coordinator runs a DuckDB version other than the one recorded in the evidence
- **THEN** the next run rebuilds and verifies every product before it publishes

### Requirement: Stale publication recovery
The system SHALL bind each candidate to the base release used to build it, reject publication from a superseded base with one in-place compare-and-swap of the release pointer, and support rebuilding from the current manifest.

#### Scenario: Shared dependency changes after validation
- **WHEN** another release replaces a shared upstream after a downstream candidate has verified
- **THEN** the candidate is rejected and a rebuilt candidate using the current upstream can publish

#### Scenario: Build interrupts before publication
- **WHEN** a build interrupts before publication
- **THEN** the previous release remains readable and a retry can publish a verified release

#### Scenario: Two candidates publish concurrently
- **WHEN** two candidates built from the same base attempt to publish
- **THEN** exactly one publishes and the other is rejected as stale

#### Scenario: Build starts from a superseded base
- **WHEN** a candidate is built from a release that is no longer active
- **THEN** its publication is rejected as stale and nothing in the catalog changes

### Requirement: Reproducible DuckDB demo
The system SHALL provide a one-command local demo, `warehouse-demo`, using generated TPC-H data and concurrent ready squad builder agents. It SHALL reject nonpositive and nonfinite scale factors, and a database location that is not a path, before opening the database.

#### Scenario: Fresh workspace demo
- **WHEN** the reviewer runs the demo
- **THEN** the system generates TPC-H SF1, publishes a verified release, shows stale rejection and recovery, a pinned read and a prune

#### Scenario: Invalid scale
- **WHEN** the configured scale is zero, negative, or nonfinite
- **THEN** initialization fails before opening the database

#### Scenario: Absent path
- **WHEN** the database location is not a string or a path
- **THEN** initialization fails with a type error and no file is created

## ADDED Requirements

### Requirement: Bounded storage
Pruning SHALL drop only artifact tables that the catalog knows, whose name is `artifact_` followed by 32 hexadecimal digits, and that neither the active release, a pinned reader nor an unfinished run references. It SHALL run before every build and never at start when a release exists. A candidate whose artifacts prune removed SHALL be refused publication.

#### Scenario: Reader session outlives its release
- **WHEN** a release is replaced while a reader still holds a pin on it
- **THEN** prune keeps every table of that release until the pin is dropped

#### Scenario: Candidate awaits publication
- **WHEN** prune runs after a run staged artifacts and before it publishes
- **THEN** the staged artifacts are kept and the run can still publish

#### Scenario: Prune overtakes an abandoned candidate
- **WHEN** prune runs after the run that staged a candidate has ended without publishing it
- **THEN** the candidate's artifacts are removed, a later publication of it is refused, and the active release is unchanged

#### Scenario: A reader's request fails
- **WHEN** a read ends in an error or is cancelled
- **THEN** its pin is released, and the next prune removes what only that read held

#### Scenario: Prune runs during a build
- **WHEN** a table is created after prune listed the tables
- **THEN** prune does not drop it

#### Scenario: Nothing holds a version
- **WHEN** a replaced release has no pin
- **THEN** the next prune drops its tables that the active release does not share and marks them dropped in the catalog

#### Scenario: A build fails
- **WHEN** a run fails after it staged artifacts
- **THEN** the next prune drops those artifacts

#### Scenario: A table the coordinator did not create
- **WHEN** the database holds a table whose name does not match the artifact pattern or that the catalog does not know
- **THEN** prune leaves it in place

#### Scenario: Repeated refreshes across restarts
- **WHEN** releases are published repeatedly with restarts in between
- **THEN** at most two generations of artifact tables exist besides pinned ones

### Requirement: Exclusive database ownership
Exactly one coordinator process SHALL own the database. On a local file a second process MUST fail at startup, and the owner MUST NOT open or close its own database file through file APIs. On MotherDuck a second coordinator MUST refuse to start while another holds a live lease.

#### Scenario: Second process starts
- **WHEN** a second process opens a database file that a coordinator owns
- **THEN** it exits with status 75 before it reads or writes anything

#### Scenario: Coordinator closes
- **WHEN** the owning coordinator stops
- **THEN** another process can open the database

#### Scenario: Owner measures its file
- **WHEN** the coordinator reports the size of its database
- **THEN** it does so without opening the file, and a second process is still refused

#### Scenario: Lease is taken over
- **WHEN** another coordinator takes the lease on a MotherDuck database
- **THEN** the former holder's next publication or prune is refused and it exits with status 75

### Requirement: Declared product changes
The system SHALL build each manifest from the products declared at the time of the run and SHALL publish whenever the candidate manifest differs from the active one or the declared products changed.

#### Scenario: A product is removed
- **WHEN** a declared product is removed and a run starts
- **THEN** the new release omits it and the next prune drops its table

#### Scenario: A product is added
- **WHEN** a product is declared and a run starts
- **THEN** the new release contains it and reuses the unchanged artifacts

### Requirement: Restart without the generator
The system SHALL load the TPC-H extension only when it generates source data.

#### Scenario: Generator is unavailable
- **WHEN** a coordinator starts on a database that has a source snapshot and the extension cannot be loaded
- **THEN** it starts and serves the active release

### Requirement: Operational events
The system SHALL report builds, publications and prunes to the `warehouse` logger of the standard library.

#### Scenario: A build runs
- **WHEN** a product is staged and verified
- **THEN** a start line names its squad and product and a verified line names its artifact and row count

#### Scenario: A release publishes
- **WHEN** a release is published
- **THEN** one line names the new release and the release it replaced

#### Scenario: Prune completes
- **WHEN** prune ends
- **THEN** one line gives the number of tables it dropped

### Requirement: Commit failure ends the coordinator
The coordinator MUST log at critical level and exit with status 70, without closing the database, when a commit of the warehouse database raises or the engine reports an internal or fatal error. A commit that writes only into the attached backup copy is the one exception: its failure is a failed backup. After any other error or interrupt it MUST roll back and report the error.

#### Scenario: Commit fails
- **WHEN** a commit of the warehouse database raises an error
- **THEN** the process exits with status 70 and never issues another statement

#### Scenario: Backup copy cannot be committed
- **WHEN** the copy into the attached backup database fails to commit
- **THEN** the backup run fails with BACKUP_FAILED and the coordinator keeps serving

#### Scenario: Rollback fails fatally
- **WHEN** a statement fails and the rollback that follows reports a fatal engine error
- **THEN** the process exits with status 70 without closing the database

#### Scenario: Restart after a failed commit
- **WHEN** the coordinator restarts after such an exit
- **THEN** it serves the old complete release or the new complete release

#### Scenario: Interrupt lands while a transaction starts or commits
- **WHEN** a cancellation arrives around the start or the commit of a transaction
- **THEN** the transaction either rolled back or committed whole, and the caller learns which from the catalog

#### Scenario: Engine invalidates itself
- **WHEN** a statement raises an internal engine error
- **THEN** the process exits with status 70 and the restarted coordinator serves a complete release

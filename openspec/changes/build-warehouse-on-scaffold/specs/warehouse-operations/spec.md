## Purpose

Describes how the warehouse coordinator is started, stopped, maintained, monitored and recovered in production.

## ADDED Requirements

### Requirement: Coordinator lifecycle
The coordinator SHALL publish a first warehouse release before it accepts requests when the database has none, and SHALL NOT change a local database that has one until a run asks it to. Told to terminate while it serves, it SHALL stop cleanly with status 0; told before it serves, it SHALL end at once.

#### Scenario: Restart with a release
- **WHEN** the coordinator starts on a local database that has an active release
- **THEN** the database file is byte for byte unchanged when it starts serving

#### Scenario: First start
- **WHEN** the coordinator starts on a database that has a source snapshot and no release
- **THEN** it prunes, builds, verifies and publishes one release and only then reports ready

#### Scenario: Stop request
- **WHEN** the coordinator receives a termination signal while it serves
- **THEN** it finishes the requests in progress, cancels the run in progress, records it as failed, closes the database and exits with status 0

#### Scenario: Told to terminate before it serves
- **WHEN** a termination signal arrives while the first release is being built
- **THEN** the process ends at once without publishing, and the next start prunes what that build left and publishes a first release

#### Scenario: Unfinished run after a crash
- **WHEN** the coordinator starts and the journal holds a run that another process left unfinished
- **THEN** the run is reported as failed at once and the journal row is settled by the next run or prune

### Requirement: Exit statuses
The coordinator MUST exit with status 70 after a failed commit, 75 when it cannot own the database now and 78 on a configuration, source or catalog error, and the service unit MUST NOT restart it after 78.

#### Scenario: Database is owned elsewhere
- **WHEN** the lock on the database is held by another process
- **THEN** the coordinator exits with 75 and the unit starts it again later

#### Scenario: Production without a source
- **WHEN** a production coordinator finds neither a release nor a source snapshot
- **THEN** it exits with 78 and generates nothing

#### Scenario: Snapshot differs from the configuration
- **WHEN** the configured source kind or scale differs from the stored source snapshot
- **THEN** the coordinator exits with 78 and changes nothing

### Requirement: One server worker
The coordinator SHALL run exactly one server worker whatever the environment requests.

#### Scenario: Worker count is set
- **WHEN** `WEB_CONCURRENCY` asks for several workers
- **THEN** the coordinator starts one worker and logs a warning

### Requirement: In-process maintenance
Pruning, backup and integrity checks SHALL run inside the coordinator process, on a schedule and on request, and each SHALL be recorded as a run.

#### Scenario: Scheduled prune
- **WHEN** the prune interval passes
- **THEN** a prune run is recorded and unreachable artifact tables are dropped

#### Scenario: Backup on a local file
- **WHEN** a backup runs
- **THEN** a copy is written under a temporary name, opened read-only by a separate process, checked, renamed, and older copies beyond the retention count are removed

#### Scenario: Backup copy is incomplete
- **WHEN** the copy fails, or leaves a write-ahead log behind after it is detached
- **THEN** the run fails with BACKUP_FAILED, the partial files are removed and no earlier copy is deleted

#### Scenario: Backup on MotherDuck
- **WHEN** a backup is requested on a MotherDuck database
- **THEN** the run fails with BACKUP_FAILED and nothing is written

#### Scenario: Integrity check finds a fault
- **WHEN** the active release names an artifact without a table or without matching evidence
- **THEN** the integrity run fails, an alert fires, and reads keep being served

#### Scenario: Published data has changed
- **WHEN** the rows of a published artifact no longer give the row count and fingerprint recorded in its evidence
- **THEN** the integrity run fails, an alert fires, and reads keep being served

### Requirement: Catalog migrations
The catalog SHALL be created and upgraded by numbered, checksummed scripts, and the coordinator MUST refuse to open a catalog it is not compatible with.

#### Scenario: Fresh database
- **WHEN** the coordinator opens an empty database
- **THEN** it applies every script in order and records each with its checksum

#### Scenario: Script was changed
- **WHEN** the checksum of an applied script differs from the packaged one
- **THEN** the coordinator exits with 78

#### Scenario: Prototype database
- **WHEN** the database holds the prototype's tables and no migration history
- **THEN** the coordinator exits with 78 and changes nothing

#### Scenario: Older build after an upgrade
- **WHEN** a build opens a catalog with newer scripts that declare themselves compatible with it
- **THEN** it starts, and when they do not it exits with 78

### Requirement: Readiness and metrics
Readiness SHALL require an active warehouse release and a database that answers within the probe budget, and metrics SHALL expose run, publication, prune, backup and storage figures under the `warehouse_` prefix.

#### Scenario: Database stops answering
- **WHEN** the readiness query does not finish within the probe budget
- **THEN** readiness fails while liveness succeeds

#### Scenario: Storage figures
- **WHEN** metrics are scraped
- **THEN** the database size, the free disk space and the number of artifact tables are reported without opening the database file

### Requirement: Engine lock-down
A production coordinator on a local file SHALL restrict the engine to its own directories, disable other external access and lock the engine configuration before it serves requests.

#### Scenario: Outside file
- **WHEN** a statement tries to read a file outside the allowed directories
- **THEN** the engine refuses it

### Requirement: Offline bootstrap
The `warehouse-init` command SHALL create the source snapshot and the first warehouse release while the service is stopped, and SHALL refuse to run beside a coordinator.

#### Scenario: Service is running
- **WHEN** `warehouse-init` is started while the coordinator owns the database
- **THEN** it exits with status 75 and changes nothing

#### Scenario: Scale differs
- **WHEN** `warehouse-init` is given a scale that differs from the existing snapshot
- **THEN** it refuses and keeps the existing data

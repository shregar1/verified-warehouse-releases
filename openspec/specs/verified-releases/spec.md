# verified-releases Specification

## Purpose

Keep TPC-H products consistent and readable while squads build, verify, and publish dependent versions concurrently.

## Requirements

### Requirement: Verified atomic releases
The system SHALL publish a complete manifest only when every artifact passed its contract for the source snapshot and all artifact dependencies match the manifest.

#### Scenario: Contract mismatch
- **WHEN** reconciliation of a staged product fails
- **THEN** the active release stays available and unchanged

#### Scenario: Reader pins a release
- **WHEN** a new release publishes during a reader session
- **THEN** that session continues resolving all products against its pinned release

### Requirement: Stale publication recovery
The system SHALL bind each candidate to the base release used to build it, reject publication from a superseded base, and support rebuilding from the current manifest.

#### Scenario: Shared dependency changes after validation
- **WHEN** another release replaces a shared upstream after a downstream candidate has verified
- **THEN** the candidate is rejected and a rebuilt candidate using the current upstream can publish

#### Scenario: Build interrupts before publication
- **WHEN** a build interrupts before publication
- **THEN** the previous release remains readable and a retry can publish a verified release

#### Scenario: Two candidates publish concurrently
- **WHEN** two candidates built from the same base attempt to publish
- **THEN** exactly one publishes and the other is rejected as stale

### Requirement: Reproducible DuckDB demo
The system SHALL provide a one-command local demo using generated TPC-H data and concurrent ready squad workers. It SHALL reject nonpositive and nonfinite scale factors before opening the database.

#### Scenario: Fresh workspace demo
- **WHEN** the reviewer runs the demo
- **THEN** the system generates TPC-H SF1, publishes a verified release, and shows stale rejection and recovery

#### Scenario: Invalid scale
- **WHEN** the configured scale is zero, negative, or nonfinite
- **THEN** initialization fails before opening the database

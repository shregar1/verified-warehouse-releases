## Purpose

Defines the named agents of the warehouse, what each of them may do, and how the coordinator runs, bounds and records their work.

## ADDED Requirements

### Requirement: Named agents with scoped capabilities
The system SHALL run builds, verification, publication, pruning and reads through named in-process agents, and each agent SHALL hold only the repositories it is allowed to write.

#### Scenario: Builder is handed another squad's product
- **WHEN** a squad builder receives a build task for a product that another squad owns
- **THEN** it refuses the task before it touches the database

#### Scenario: Agent lacks a write path
- **WHEN** the janitor, a builder or the analyst is composed
- **THEN** it holds no repository that can move the release pointer or write evidence

#### Scenario: Agents are the production path
- **WHEN** a release run executes in the coordinator
- **THEN** every build, verification, publication and prune of that run passes through the `run` method of the owning agent

### Requirement: Separation of duties
The catalog MUST record the builder and the verifier of every artifact, MUST refuse evidence whose verifier is its builder or whose builder is outside the product's squad, and MUST refuse a release pointer moved by any identity other than the release coordinator.

#### Scenario: Builder certifies its own artifact
- **WHEN** evidence is written with the builder's identity as verifier
- **THEN** no evidence row is stored and the artifact cannot be published

#### Scenario: Another identity moves the pointer
- **WHEN** a statement sets the active release with a mover other than the release coordinator
- **THEN** the catalog rejects the statement

#### Scenario: Builder identity is derived
- **WHEN** the verifier records evidence
- **THEN** the builder is read from the artifact row inside the inserting statement and not from the caller

#### Scenario: Null identities
- **WHEN** a statement leaves the mover, the verifier or the requesting squad empty
- **THEN** the constraint still rejects the row

### Requirement: Deterministic decisions
No language model call SHALL take part in planning, building, verification, publication or pruning.

#### Scenario: Decision path imports
- **WHEN** the modules of the agents and of the warehouse repositories are inspected
- **THEN** none of them imports a language model utility or service

### Requirement: Durable run journal
Every run SHALL be recorded in the journal before its work starts and SHALL reach exactly one final status through a guarded write.

#### Scenario: Coordinator crashes during a run
- **WHEN** the coordinator is killed while a run is unfinished and then restarts
- **THEN** the run is reported FAILED with the code INTERRUPTED, its staged artifacts are unreachable from any release, and the next prune drops them

#### Scenario: Final status is written twice
- **WHEN** a failure write reaches a run that has already been published
- **THEN** the write changes no row and the run stays PUBLISHED

#### Scenario: Request is cancelled during admission
- **WHEN** the caller disconnects while its run is being admitted
- **THEN** the run is either absent from the journal or recorded and executed, never recorded and left unexecuted

#### Scenario: Run exceeds its time limit
- **WHEN** a build or a run passes its time limit
- **THEN** the statement in flight is interrupted, its transaction rolls back, and the run ends FAILED

### Requirement: Bounded concurrent work
The coordinator SHALL run every DuckDB call off the event loop on bounded executors, SHALL build independent products of one level concurrently, and SHALL refuse reads beyond its backlog.

#### Scenario: Independent squads build
- **WHEN** two products of the same level need rebuilding
- **THEN** their staging transactions are open at the same time

#### Scenario: Read backlog is full
- **WHEN** more reads wait than the backlog allows
- **THEN** further reads answer 503 and running reads are unaffected

#### Scenario: Readiness during a long read
- **WHEN** every request read slot is busy
- **THEN** the readiness probe still completes on its reserved thread

### Requirement: Stale base retry
A run whose publication is refused because its base was superseded SHALL rebuild from the current release once and SHALL fail with STALE_BASE when the second publication is refused too.

#### Scenario: Base moves once
- **WHEN** the base of a run is replaced before the run publishes
- **THEN** the run rebuilds on the new base and publishes

### Requirement: External agents through MCP
External agents SHALL reach the warehouse only through the MCP worker and the agent access rules, and a builder agent SHALL be limited to the products of its squad.

#### Scenario: External builder starts a run for its squad
- **WHEN** a builder agent requests a run for a product its squad owns, on behalf of a person of that squad
- **THEN** the run is accepted and recorded with the agent and the person

#### Scenario: In-process agent is given a credential
- **WHEN** the agent configuration lists the release coordinator, the contract verifier or the janitor
- **THEN** the configuration is rejected and the coordinator does not start

#### Scenario: Analyst agent
- **WHEN** the analyst agent calls a run or maintenance operation
- **THEN** the API answers 403

#### Scenario: Every pair is decided
- **WHEN** the authorization matrix test runs
- **THEN** every API definition has an expected outcome for every agent name and the outcomes match

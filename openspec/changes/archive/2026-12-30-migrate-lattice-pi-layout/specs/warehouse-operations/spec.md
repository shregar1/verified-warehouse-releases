## ADDED Requirements
### Requirement: Layered application compatibility
The coordinator SHALL use the Lattice Pi controller, service, repository and application boundaries while keeping the existing ten HTTP operations, scripts and on-disk formats.
#### Scenario: Existing installation
- **WHEN** the new entry point opens a valid existing warehouse and account database
- **THEN** the active release, artifact identities and authorized accounts remain usable without a rebuild
#### Scenario: Local validation
- **WHEN** the operator runs make adversarial
- **THEN** all migrated tests are discovered and all ten operations are exercised

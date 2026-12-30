## ADDED Requirements
### Requirement: Persistent record fields
Every persistent Alpha record SHALL carry a UUID urn, created_at, updated_at, is_deleted and JSON metadata independently of any request URN.
#### Scenario: Existing records
- **WHEN** the store is upgraded again
- **THEN** existing IDs and record URNs are preserved and public product samples keep their original columns

### Requirement: User type lookup
SQLite SHALL seed reader and operator in user_type_lk and link each local user by a non-null users.user_type_id foreign key to user_type_lk.id.
#### Scenario: Account upgrade
- **WHEN** a legacy database with role codes is opened
- **THEN** the migration retains numeric IDs, roles, verifiers and active session relationships

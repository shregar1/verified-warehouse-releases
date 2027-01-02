## ADDED Requirements

### Requirement: Current release for new readers
The system SHALL give a reader that starts after a publication has completed the newly published release, even when the system reuses earlier release lookups. A reader SHALL keep the release it started with.

#### Scenario: Read, publish, read again
- **WHEN** a release has been read and another release is then published
- **THEN** the next reader receives the new release
- **AND** a reader already open keeps the earlier one

#### Scenario: Publication fails
- **WHEN** a publication is rejected or its transaction does not commit
- **THEN** the next reader receives the release that is active in the database

#### Scenario: First publication
- **WHEN** a read is refused because nothing is published yet and a release is then published
- **THEN** the next reader receives that release

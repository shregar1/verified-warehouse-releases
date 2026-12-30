## ADDED Requirements
### Requirement: Lattice response contract
The ten JSON operations SHALL return transactionUrn, referenceUrn, status, responseMessage, responseKey, data, errors and timestamp. The boundary SHALL map application exceptions to HTTP errors while preserving status and retry headers.
#### Scenario: Successful read
- **WHEN** a reader fetches a release
- **THEN** data contains the release and transactionUrn matches the response header
#### Scenario: Failed request
- **WHEN** a controller or middleware denies a request
- **THEN** status is FAILED and data is empty and credentials and internal exception messages are withheld

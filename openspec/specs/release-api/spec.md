# release-api Specification

## Purpose

Lets other programs read verified releases and request refreshes over HTTP from the one coordinator process, so that they never open the database themselves.

## Requirements

### Requirement: Pinned reads over HTTP
The server SHALL answer a product read with the release id, the artifact id, the row count, and sample rows, all taken from one release. Decimal values SHALL be returned as strings.

#### Scenario: Product is read
- **WHEN** a declared product is read
- **THEN** the response names one release, and its artifact, count, and sample are that release's

#### Scenario: Unknown product is read
- **WHEN** an undeclared product is read
- **THEN** the server answers 404

#### Scenario: Product is declared but not released yet
- **WHEN** a product that was declared after the active release published is read
- **THEN** the server answers 404

### Requirement: Refresh over HTTP
The server SHALL rebuild the requested products and their consumers, publish the result as a new release, and return it. It SHALL reject a request that names an undeclared product, or that carries an unknown key, before building anything.

#### Scenario: Refresh publishes
- **WHEN** a refresh names declared products
- **THEN** the server answers with a new release in which those products and their consumers have new artifacts

#### Scenario: Unknown product is refreshed
- **WHEN** a refresh names an undeclared product
- **THEN** the server answers 422 and publishes nothing

#### Scenario: Refresh is misspelled
- **WHEN** a refresh carries a key other than the list of products
- **THEN** the server answers 422 and publishes nothing

#### Scenario: Refresh fails verification
- **WHEN** a product fails its contract during a refresh
- **THEN** the server answers 500, the active release is unchanged, and the next refresh is accepted

#### Scenario: Publication race is lost
- **WHEN** the release a refresh was built on is superseded before the refresh publishes
- **THEN** the server answers 409 and the active release is unchanged

### Requirement: One refresh at a time
The server SHALL run at most one refresh at a time. It SHALL reject a refresh that arrives while another is running, without building anything for it. A running build SHALL NOT delay reads.

#### Scenario: Refreshes overlap
- **WHEN** a refresh arrives while another is building
- **THEN** it is answered 409 at once, no build starts for it, and the running refresh still publishes

#### Scenario: Product is read during a refresh
- **WHEN** a product is read while a refresh is building
- **THEN** the read is answered from the active release without waiting for the build

### Requirement: Storage bounded under refresh
The server SHALL prune before every build: before the first build at start and before each refresh. Repeated refreshes SHALL keep at most two generations of artifact versions, the active release and either the release it replaced or the last unfinished attempt, plus any release that a response in progress is reading.

#### Scenario: Products are refreshed repeatedly
- **WHEN** the same products are refreshed many times in a row
- **THEN** the database holds the artifact versions of two releases

#### Scenario: Earlier run died during the first build
- **WHEN** the server starts on a database that has no release and holds what an earlier run built before it died
- **THEN** it removes that run's artifact versions before it builds

### Requirement: Access control
The server SHALL require a reader token at startup on every address. It SHALL require a valid bearer for all requests except health and login. Only operators SHALL refresh or administer users. The server SHALL trim configured credentials and refuse duplicate service credentials.

#### Scenario: Token is missing or wrong
- **WHEN** a protected request within the rate budget lacks a valid bearer
- **THEN** the server answers 401 before reading its body and closes the connection

#### Scenario: Health check needs no token
- **WHEN** the database is available and a caller requests health
- **THEN** the server returns only a status of ok

#### Scenario: Token is missing at startup
- **WHEN** the server starts with no reader credential or one that is only whitespace
- **THEN** it exits before opening the database even on loopback

### Requirement: Server lifecycle
The server SHALL be the single coordinator process for its database. It SHALL publish a first release before accepting requests when the database has none, and SHALL NOT change a database that has one until a refresh asks it to. When it is interrupted or told to terminate while it accepts requests, it SHALL finish requests in progress, unless a further interrupt cuts them short, and exit with status 0, with everything it published on disk.

#### Scenario: First start
- **WHEN** the server starts on a database that has no release
- **THEN** it builds and publishes all products before it accepts requests

#### Scenario: Start with a release
- **WHEN** the server starts on a database that holds a release, with or without what an unfinished refresh left
- **THEN** it accepts requests without having changed the database

#### Scenario: Server stops
- **WHEN** the server receives an interrupt or a termination signal while it accepts requests, and the disk has room
- **THEN** it finishes requests in progress and exits with status 0, and the database file holds the last published release without a write-ahead log beside it

#### Scenario: Another signal while it stops
- **WHEN** a further interrupt or termination signal arrives after the stopping server has finished its requests
- **THEN** it closes the database and exits with status 0

#### Scenario: Told to terminate before it serves
- **WHEN** a termination signal arrives while the server is still generating data or building the first release
- **THEN** the process ends at once without publishing, and the next start removes what that build left and publishes a first release

#### Scenario: Commit fails while serving
- **WHEN** a commit fails during a refresh, for example on a full disk
- **THEN** the server process exits with status 70, and once restarted it serves a complete verified release

#### Scenario: Restart while the disk is still full
- **WHEN** the server is restarted after a failed commit and the disk is still full
- **THEN** it serves the last published release, and a refresh that fails there does not change it

### Requirement: Lattice response contract
The ten JSON operations SHALL return transactionUrn, referenceUrn, status, responseMessage, responseKey, data, errors and timestamp. The boundary SHALL map application exceptions to HTTP errors while preserving status and retry headers.
#### Scenario: Successful read
- **WHEN** a reader fetches a release
- **THEN** data contains the release and transactionUrn matches the response header
#### Scenario: Failed request
- **WHEN** a controller or middleware denies a request
- **THEN** status is FAILED and data is empty and credentials and internal exception messages are withheld

### Requirement: Layer-specific contracts
Alpha SHALL separate transport requests from service commands and storage records while retaining the ten existing API operations.

#### Scenario: Creating an account
- **WHEN** the service stores an account
- **THEN** the repository receives a salt and verifier without the plaintext password

#### Scenario: Refresh retry
- **WHEN** the orchestrator returns a replayed result
- **THEN** the controller sets replay status on the response without exposing internal fields in data

#### Scenario: Discovering layer tests
- **WHEN** the suite is run from the repository root
- **THEN** test modules mirror source packages and each contains one test class

### Requirement: Signed HTTP device context
The request middleware SHALL verify exactly one X-Device-Fingerprint and retain matching request and reference identifiers before and after authentication.

#### Scenario: Untrusted device
- **WHEN** a fingerprint is missing, duplicated, malformed or incorrectly signed
- **THEN** return HTTP 400 before dispatch without logging the supplied value

#### Scenario: Authenticated device
- **WHEN** a verified request authenticates without an idempotency key
- **THEN** post-validation context carries the verified identity and preserves the original correlation fields

## ADDED Requirements
### Requirement: Explicit origin policy
Every controller SHALL declare access. The origin SHALL apply peer and user restrictions, reject ambiguous framing and control characters, and set browser security headers even on errors.
#### Scenario: Protected request
- **WHEN** a peer or authenticated account is denied
- **THEN** no controller work runs and the request has a traceable rejection
#### Scenario: Transport
- **WHEN** the connection uses HTTPS
- **THEN** the response includes strict transport security

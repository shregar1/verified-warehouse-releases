## REMOVED Requirements

### Requirement: Upload one document
**Reason**: The warehouse has no document upload. The API, its storage and its tables are deleted with the upload slice.
**Migration**: None. No deployment of the upload API exists. Callers use the `release-api` operations.

### Requirement: Restrict uploads
**Reason**: The upload API is removed.
**Migration**: Authentication and user type checks stay in the generic request path and are specified for the warehouse operations in `release-api`.

### Requirement: Preserve committed documents
**Reason**: The document tables and the object storage binding are removed.
**Migration**: None. Durability of warehouse releases is specified in `verified-releases`.

### Requirement: Limit upload work
**Reason**: The upload concurrency middleware is removed with the upload API.
**Migration**: Bounded work for warehouse reads and runs is specified in `agent-runtime` and `release-api`.

### Requirement: Verify stored contents
**Reason**: Stored objects no longer exist.
**Migration**: None. Verification of warehouse artifacts is specified in `verified-releases`.

### Requirement: Authorize before parsing
**Reason**: The multipart upload it protected is removed.
**Migration**: The generic payload and authorization middlewares keep the order, and `release-api` requires the permission check before the request body is read.

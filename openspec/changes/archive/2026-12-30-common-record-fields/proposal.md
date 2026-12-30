## Why
Persistent records need stable identity and lifecycle fields across SQL and NoSQL.
## What Changes
Add UUID urn, created_at, updated_at, is_deleted and JSON metadata while retaining existing keys and request correlation.
## Capabilities
### Modified Capabilities
- warehouse-access: separate record identity from transaction identity.
## Impact
DuckDB tables, account storage, audit sink, blocklist and shared limits.

Standardize the release-api response DTO, controller exception translation and the user type foreign key while retaining operation semantics.

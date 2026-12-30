# Design
## Context
The single-process server can be reached through a local proxy. A build lock alone does not limit sequential requests.
## Goals / Non-Goals
Enforce access at the origin. Cloudflare account changes, self-signup and email recovery are outside this change.
## Decisions
Reserve separate environment tokens for reader and operator service access. Store salted scrypt verifiers and expiring session digests in a private SQLite sidecar so authentication transactions do not affect the DuckDB release catalog. Only operators provision users. Apply bounded process-wide budgets before work and give refresh builds a separate budget. Limit streamed bodies before parsing. Return generic errors and no-store responses.
## Risks / Trade-offs
Shared budgets may affect other clients. Use edge identity limits as well. Protect the sidecar in backups. Existing clients must migrate to operator credentials for writes.

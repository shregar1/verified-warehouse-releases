## Decision
Adapt the Lattice Pi controller and DTO layers from scaffold-migration at 84ad19c. Keep the ten current HTTP operations, service tokens, SQLite identities and DuckDB release catalog. The scaffold prototype's incompatible catalog, document example, external infrastructure and placeholder release API are excluded. Keep its worktree independent.

Use one app-scoped refresh gate and one warehouse owner. FastAPI dispatches synchronous handlers on worker threads. Request dependencies select the current application. Repositories execute SQL within the coordinator's transaction. Existing scripts and module imports remain compatibility entry points.

## Verification
Compare the complete OpenAPI schema with the pre-migration version, reopen pre-migration files and run the adversarial target with the existing dependency lock.

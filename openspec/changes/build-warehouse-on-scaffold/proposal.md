## Why

The verified warehouse release coordinator is a 231-line prototype (`legacy/warehouse.py`) with no API, no authentication, no run history and no operations, and the hardening it needs (`run-coordinator-in-production` in the main checkout) is still a proposal. The Lattice scaffold in this worktree has the request path, security, agent access, MCP worker and release tooling the prototype lacks, but its only feature is a document upload that the warehouse does not need.

## What Changes

- **BREAKING** Remove the document-upload slice (API, storage binding, scanning, reconciliation, paired backup, its migrations, timers, alerts and tests). The generic layers, utilities, middlewares and deployment tooling stay.
- **BREAKING** Rename the product from lattice to warehouse: distribution `verified-warehouse`, console scripts `warehouse-*`, environment prefix `WAREHOUSE_`, units `warehouse*.service`, roots `/srv/warehouse` and `/etc/warehouse`, metric prefix `warehouse_`, MCP server name `warehouse`.
- Rebuild the prototype as layers of the scaffold: one coordinator process owns one DuckDB database (a local file, or MotherDuck behind an explicit switch) that holds the artifacts, the release catalog, the verification evidence and the run journal.
- Run the work through named in-process agents (four squad builders, a contract verifier, a release coordinator, a janitor, an analyst) with separation of duties enforced by repositories and catalog constraints. No language model takes part in any decision.
- Add seven HTTP operations in the scaffold conventions: product list and read, active release read, asynchronous release runs (202, then polling), run read and list, and administrator maintenance runs.
- Implement every hardening item of the pending proposal: exclusive ownership, a failed commit ends the process, bounded storage through pruning with pins, definition digests, declared product changes, restart without writing, one run at a time, operational events.
- Run pruning, backup and integrity checks inside the coordinator, on a schedule and on request.
- Carry all 19 prototype tests over as pytest equivalents, cover every operation in the strict simulation, then delete `legacy/`.

## Capabilities

### New Capabilities

- `release-api` covers reading warehouse releases and starting and following release runs over the authenticated HTTP API.
- `agent-runtime` covers the named agents, their scoped capabilities, the run journal and the rules for external agents.
- `warehouse-operations` covers the coordinator lifecycle, exit statuses, in-process maintenance, catalog migrations, readiness and metrics.

### Modified Capabilities

- `verified-releases` gains definition digests, builder and verifier separation, bounded storage, exclusive ownership, declared product changes, restart without the generator, operational events and the fatal commit rule.
- `document-upload` is removed.
- `release-operations` drops upload reconciliation and storage binding and covers warehouse recovery instead.
- `runtime-lifecycle` drops storage and scanner probes and bounds the warehouse probe.

## Impact

The 44 files of the upload slice are deleted, and the 59 tracked files that name the old brand are edited or renamed. New code lands under `agents/warehouse/`, `repositories/warehouse/`, `utilities/warehouse/`, `utilities/database/duckdb.py`, `services/`, `orchestrator/api/v1/`, `controllers/api/v1/`, `dtos/`, `constants/`, `exceptions/app/warehouse/` and `migrations/warehouse/`. PostgreSQL and Redis become optional in production. Deployments need new unit names, a state directory for the database, an explicit DuckDB memory limit and one bootstrap run of `warehouse-init`. MotherDuck support is designed but cannot be tested here and stays behind `WAREHOUSE_ALLOW_MOTHERDUCK=1` until an acceptance run passes. Prototype database files are not converted.

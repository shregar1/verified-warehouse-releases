# Design: the verified warehouse on the scaffold

Paths are relative to the worktree root. Abbreviations: `RUN` is the pending proposal `openspec/changes/run-coordinator-in-production/` of the main checkout; `MAPS` is `/private/tmp/claude-501/s/722120066901/scratchpad/alpha/maps`; `EF` is `/private/tmp/claude-501/s/722120066901/scratchpad/alpha/reference/engine-facts-orchestrator.txt`; `LA` is `/private/tmp/claude-501/s/722120066901/scratchpad/alpha/tmp/lead-architect`. Every DuckDB behaviour cited was measured on DuckDB 1.4.4 and Python 3.13.7. UNVERIFIED marks what was not run here.

## 1. Architecture overview

### 1.1 Processes

- **Coordinator** (`warehouse.service`): one Python process, uvicorn with exactly one worker, started as `python -I -m main`. It serves the HTTP API, runs every in-process agent and is the only process that opens the DuckDB database.
- **MCP workers** (`warehouse-mcp@<agent>.service`): one per external agent. They call the coordinator over HTTP with the agent headers and never open DuckDB.
- **Log prune timer** (`warehouse-prune.timer`): prunes the PostgreSQL access logs (`scripts/prune_logs.py`), not DuckDB.
- **Offline commands**: `warehouse-init` (source snapshot and first release, service stopped), `warehouse-demo`, `warehouse-token`, `warehouse-agent-key`, `warehouse-simulate`.

### 1.2 Stores

- **DuckDB** (`WAREHOUSE_DATABASE`: a file or `md:<name>`), always needed: source tables, artifact tables, catalog, evidence and run journal, all in schema `main`.
- **PostgreSQL** (`DATABASE_URL`), optional: `transaction_log` and `staff_access_log`. Without it the logs go to `middleware.sqlite3` under `local_directory` (`repositories/middleware_log.py:17-28`).
- **Redis**, optional: rate-limit counters. With one process the in-process counters are exact.
- **MongoDB**, optional and unchanged: the block list.

### 1.3 Threads and executors

One `duckdb.connect()` lives as long as the process. Every operation gets its own cursor, created and closed on the thread that uses it. The event loop never calls DuckDB. `DuckDBDatabaseUtility` owns four lanes:

- READ `wh-read`, 4 threads: request reads hold one of 3 permits (backlog 32, then 503); the fourth thread is reserved for the readiness probe.
- WORK `wh-work`, 2 threads: one staging transaction (build plus verify) per product.
- CONTROL `wh-control`, 1 thread: admission, publish, prune, run status writes, migrations, lease.
- MAINTENANCE `wh-maint`, 1 thread: backup, integrity check, checkpoint.

The single CONTROL thread serialises every write to the pointer and the journal, so inside one process those writes never conflict.

### 1.4 Lifecycle

**Startup**. `create_app` opens nothing; steps 2 to 7 run in the lifespan.

1. `main.run()` builds the app and `Settings` validates (section 7). Invalid: exit 78.
2. `compose_crew(settings)` builds the objects. `crew.open()` takes the sidecar lock `<database>.lock` (`fcntl.flock`, exclusive, non-blocking; busy: exit 75), connects (DuckDB lock conflict: exit 75), applies the engine settings and, in production, the lock-down.
3. One read transaction inspects the catalog, and section 3.5 decides: migrate, continue or exit 78. A snapshot whose kind or scale differs from the settings: exit 78.
4. `md:` only: capability probe and lease (section 5.6).
5. `ReleaseIndex` is loaded from the pointer and the release rows. This comes after the lease, because another holder can publish until then.
6. No active release: a source snapshot is required (development generates it; production exits 78 and names `warehouse-init`). The coordinator agent then prunes, builds, verifies and publishes the first release before the lifespan yields. A failure exits 78.
7. `ReleaseWorker` and `MaintenanceScheduler` start, the gate becomes `ACTIVE`, the lifespan yields.

With a release present on a file target, steps 3 and 5 only read: no epoch bump, no journal write, no prune, no probe. Measured: such a start leaves the file byte-identical with the same mtime and no WAL (`LA/l03.out`, part F). This keeps RUN's rule that a restart serves from a full disk (RUN's claim, UNVERIFIED here).

*One conflict with the decisions.* Decision 6 says unfinished runs "are marked failed at startup"; a write at start would break the rule above. Both hold: each process has an in-memory `boot_id`, stored on the runs it admits; from startup on, every read reports a `RUNNING` row of another boot as `FAILED` with `INTERRUPTED`, and the next admission or prune settles the row durably with a guarded update.

**Shutdown** (SIGTERM once serving): uvicorn stops accepting; the scheduler stops; the worker cancels the run in progress and writes `FAILED`, `SHUTDOWN`; executors drain; the database closes; the lock is released; exit 0. Before the server has started a signal ends the process at once, as RUN requires (`LA/l07.out`); the next start prunes and builds again.

**Crash**: DuckDB recovers to the last commit. Uncommitted staging vanishes, unpublished artifacts are in no manifest and get pruned, the pointer names one complete release, and unfinished runs are reported interrupted.

**Exit statuses**: 0 clean stop; 70 a COMMIT raised or the engine invalidated itself (restarted); 75 the database cannot be owned now (restarted); 78 configuration, source or catalog error (`RestartPreventExitStatus=78`). Startup refusals raise `StartupError(status)`; the lifespan records the status on `app.state.exit_status` and unwinds, uvicorn raises `SystemExit(3)`, and `main.run()` exits with the recorded status instead (`LA/l06.out`).

## 2. Layer mapping

### 2.1 New files

**Constants**

- `constants/warehouse/{__init__,squad,product,source,status,limit}.py`: `Squad` (`SHARED_MODELS`, `SALES`, `FULFILLMENT`, `REPORTING`) with `SQUAD_LABEL` and `SQUAD_BUILDER`; `PRODUCTS: dict[str, ProductDTO]`, the SQL moved verbatim from `legacy/products.py:16-106`, a mutable registry read at call time so tests can `patch.dict` it; `FIXTURE_SOURCE`, pure SQL for the TPC-H tables the products read; `RunStatus`, `RunKind`, `RunAction`, `SourceKind`, `FailureCode`, `GateState`, `ExitStatus`; `WarehouseLimit`.
- `constants/api/definition/{product,release,run,maintenance}.py` and `constants/api/description/{product,release,run,maintenance}.py`: the area classes `ProductAPI`, `ReleaseAPI`, `RunAPI`, `MaintenanceAPI` mixed into `APIDefinition`, and their descriptions (mirror `constants/api/definition/document.py:22-45`).

**DTOs**

- `dtos/warehouse/{__init__,abstraction,product,release,run,principal,artifact}.py`: `ProductDTO`, `ReleaseDTO`, `CandidateDTO`, `RunDTO`, `RunProductDTO`, `PrincipalDTO`, `ArtifactDTO`, `EvidenceDTO`. All frozen.
- `dtos/agent/warehouse/{__init__,abstraction,build,certify,release,prune,read,audit}.py`: the task and result DTOs of section 5.2.
- `dtos/request/{product,release,run,maintenance}/` and `dtos/response/{product,release,run,maintenance}/`: one request DTO per operation (section 6), mirroring `dtos/request/document/`.

**Exceptions**: `exceptions/app/warehouse/{__init__,abstraction,errors}.py`. `IWarehouseException(IAppException)` carries a fixed `message`, `key`, `code` and `status_code` (`abstractions/exception.py:4-10`) and is rendered by the existing handler (`application.py:151`). Classes: `ContractError`, `PublicationError`, `StaleReleaseError(PublicationError)`, `PlanError`, `FencedError`, `SquadForbiddenError` and `ForceForbiddenError` (403), `ProductNotFoundError`, `ReleaseNotFoundError` and `RunNotFoundError` (404), `RunConflictError` (409), `NoReleaseError`, `WarehouseBusyError` and `WarehouseUnavailableError` (503), `StartupError`. Each has a `detail` attribute with the prototype's message fragment; `detail` reaches logs, tests and the journal, never an error response.

**Utilities**

- `utilities/database/duckdb.py`: `DuckDBDatabaseUtility(IDatabaseUtility)`, `DuckDBSession` and `DatabaseBusyError` (a full READ backlog, which the analyst maps to `WarehouseBusyError`). Generic; it knows no warehouse rule.
- `utilities/warehouse/{__init__,abstraction,gate,entitlement,digest,plan,events}.py`: `WarehouseGateUtility` (state, epoch, boot id, the pin lock, `PinRegistry`, `ReleaseIndex`), `EntitlementUtility`, `DigestUtility`, `PlanUtility`, `BuildEventsUtility`.

**Repositories**: `repositories/warehouse/{__init__,abstraction,source,artifact,evidence,release,run,prune,reader}.py`. `IWarehouseRepository(ILayer, ABC)` is the base for a table in DuckDB, as `IDocumentRepository` is for MongoDB (`repositories/document.py:8-18`). One class per writer: `SourceRepository`, `ArtifactRepository`, `EvidenceRepository`, `ReleaseRepository`, `RunRepository`, `PruneRepository`, `ReaderRepository`. Methods are synchronous, take the open `DuckDBSession` first and exchange DTOs.

**Agents**: `agents/warehouse/{__init__,abstraction,builder,shared_models,sales,fulfillment,reporting,verifier,coordinator,janitor,analyst,crew}.py`. `IWarehouseAgent(IAgent)`, `BuilderAgent`, four squad subclasses that only set `name` and `squad`, `VerifierAgent`, `CoordinatorAgent`, `JanitorAgent`, `AnalystAgent`, and `Crew` with `compose_crew(settings) -> Crew`: the one composition function, used by `create_app`, the tests, `warehouse-init`, `warehouse-demo` and crash-test children.

**Services**

- `services/warehouse/{__init__,worker,scheduler,state}.py`: the lifespan-owned `ReleaseWorker` and `MaintenanceScheduler`, plain classes with `running()` (mirror `services/transaction_log.py:20-39`), and the `app.state` getters (mirror `services/upload.py:22-52`).
- `services/{product_list,product_fetch,release_fetch,run_create,run_fetch,run_list,maintenance_create}.py`: one request service per operation.

**Orchestrators and controllers**: `orchestrator/api/v1/<operation>.py` and `controllers/api/v1/<operation>.py` under the same seven names (mirror `orchestrator/api/v1/upload.py:16-34` and `controllers/api/v1/upload.py:16-28`). `controllers/api/v1/__init__.py` exports `CONTROLLERS`, which `create_app` registers in a loop.

**Catalog migrations**: `migrations/warehouse/__init__.py` (the runner) and `migrations/warehouse/0001_catalog.sql`.

**Entry points and scripts**: `production.py` (`production_settings`, `production_app`, moved from `scripts/verify_release.py:30-56`), `scripts/{init,demo,token,verify_backup}.py`, `scripts/simulation/journeys/{warehouse,agent}.py`.

**Deploy and docs**: `deploy/warehouse-mcp@.service` and `docs/warehouse.md`. The other units and the monitoring files are the scaffold's, renamed.

### 2.2 Scaffold files to modify

- `application.py`: delete the upload wiring at `:16,34,42,44,46,50,60,66-67,92-93,112-113,128-133,136,148-149,157,159-164,173`; add the parameter `open_warehouse: bool = True`; in the lifespan open the crew, worker and scheduler after `logs.initialize()` (`:121`) and close them first; set `app.state.crew` and `app.state.release_worker`; override `UtilityDependency(Utility.DUCKDB_DATABASE)` in the way of `:148-149`; register `CONTROLLERS`.
- `configurations/runtime.py` (section 7), `controllers/health/routes.py:24-30`, `utilities/metrics.py:12-22,58-75`, `main.py`, `migrations/__init__.py`, `migrations/__main__.py:37`, `middlewares/__init__.py:16,56`, `middlewares/request/__init__.py:4,10`.
- `constants/api/{operation_key,summary,tag,message,resource,path,size,agent_access}.py`, `constants/api/definition/{__init__,responses}.py`, `constants/api/description/__init__.py`, `constants/layer/{agent,service,orchestrator,repository,utility,model}.py`, `constants/lookup/user_type.py`, `constants/middleware/rate_limit.py`, `constants/mcp.py:23`, `constants/mongo.py:18`.
- `factories/{agent,service,orchestrator,repository,utility,model}.py` and `dtos/configuration/auth/agent.py`.
- `mcp_server/{__main__,server,tools}.py`: drop the metadata special case (`mcp_server/tools.py:10,21,66-67,77-78,83-90`, `mcp_server/__main__.py:8,35-37,41`).
- `scripts/{verify_release,smoke_wheel,timer_metrics,provision_blacklist,prune_logs}.py`, `scripts/simulation/__main__.py`, `scripts/simulation/journeys/__init__.py`.
- `deploy/build.sh`, `deploy/release.py`, `deploy/monitoring/prometheus.yml`, `.github/workflows/{checks,release}.yml`, `pyproject.toml`, `uv.lock`, `.env.example`, `.gitignore`, `README.md`, `docs/{release,monitoring,mcp}.md`.
- The surviving tests named in `MAPS/upload-slice.md` section 5.5, and `tests/conftest.py`.
- Rename-only edits in every other file that names the brand (59 tracked files match `git grep -Iil lattice` outside `legacy/` and `openspec/`).

### 2.3 Files to delete

- The upload slice: the 44 files of `MAPS/upload-slice.md` section 5.1, listed in `tasks.md` 2.2, the backup and reconcile units under their new names. `openspec/specs/document-upload/spec.md` goes when this change is archived, the other 43 by hand. The PostgreSQL script `0004_middleware_logs.sql` becomes `0001_middleware_logs.sql`; no deployed database exists.
- `deploy/warehouse-mcp.service`, replaced by the template `deploy/warehouse-mcp@.service`.
- At the end: `legacy/`.

Kept although the warehouse does not use them: the generic S3 utility with its probe counter and alert, the `aws` and `images` extras, and `--extra aws` in `deploy/build.sh`. `scripts/backup.py` goes with the slice, so the access logs rely on the PostgreSQL provider's backups.

### 2.4 Registry entries

- `Agent` and `AgentFactory.registry()`: `SHARED_MODELS_BUILDER`, `SALES_BUILDER`, `FULFILLMENT_BUILDER`, `REPORTING_BUILDER`, `CONTRACT_VERIFIER`, `RELEASE_COORDINATOR`, `JANITOR`, `ANALYST`, each mapped to its class.
- `Service`, `Orchestrator`, their factories and, in lower case, `APIOperationKey`: `PRODUCT_LIST`, `PRODUCT_FETCH`, `RELEASE_FETCH`, `RUN_CREATE`, `RUN_FETCH`, `RUN_LIST`, `MAINTENANCE_CREATE`.
- `Repository` and `RepositoryFactory`: `WAREHOUSE_SOURCE`, `WAREHOUSE_ARTIFACT`, `WAREHOUSE_EVIDENCE`, `WAREHOUSE_RELEASE`, `WAREHOUSE_RUN`, `WAREHOUSE_PRUNE`, `WAREHOUSE_READER`, `BLACKLIST`.
- `Utility` and `UtilityFactory` gain `DUCKDB_DATABASE`, `WAREHOUSE_GATE`, `WAREHOUSE_ENTITLEMENT`, `WAREHOUSE_DIGEST`, `WAREHOUSE_PLAN`, `WAREHOUSE_EVENTS`.
- `Model` loses `DOCUMENT`; the catalog is SQL and rows travel as DTOs.
- `UserType`: `ADMIN`, `ENGINEER`, `ANALYST`.
- `APITag` and `APIResource`: `PRODUCT`, `RELEASE`, `RUN`, `MAINTENANCE`.
- `APISummary`, `APIMessage`, `APIPath`: one entry per operation; `APISize` for the two POSTs. No new `APIUser` or `APIAction`: `constants/api/action.py:8-10` has `CREATE`, `FETCH` and `LIST`.
- `APIAgentAccess` gains `EXTERNAL_READ`, `BUILDER_READ`, `BUILDER_WRITE` (section 6.2).
- `APIResponses`: `ERRORS` gains 404; one response map per operation.
- `RateLimit.RULES`: `RUN_CREATE` 6 per 60 s and `MAINTENANCE_CREATE` 2 per 60 s, per caller.

Factory entries are classes. Objects owned by the lifespan (database, gate, agents) are passed by constructor inside `compose_crew`; requests reach them through `services/warehouse/state.py`.

## 3. Domain model and DuckDB catalog schema

### 3.1 Domain

- **Product**: `ProductDTO(name, squad, dependencies, grain, sql, reference)`. Its `contract` is the SHA-256 of the canonical JSON of `{dependencies, grain, sql, reference}`; the squad is left out, as RUN leaves out the owner. Grain names must match `^[a-z_][a-z0-9_]*$`.
- **Source snapshot**: one row with the kind (`FIXTURE` or `TPCH`), scale and id of the source tables.
- **Artifact**: an immutable table `artifact_<uuid4 hex>` and a catalog row saying who built it, for which product, source, contract, engine and inputs.
- **Evidence**: one row per verified artifact, written only by the verifier.
- **Release**: an immutable manifest `{product: artifact}` with a sequence number. The **pointer** is the single row naming the active release.
- **Run**: one journal row per release or maintenance run; `run_product` records what it was asked for and did.

Canonical JSON is `json.dumps(value, sort_keys=True, separators=(",", ":"))`. Timestamps are naive UTC bound from Python. `engine` is `SELECT library_version FROM pragma_version()`.

### 3.2 Schema

`migrations/warehouse/0001_catalog.sql`, exactly as run in `LA/l03.out` and `LA/l04.out`:

```sql
CREATE TABLE source_snapshot (id VARCHAR NOT NULL, kind VARCHAR NOT NULL CHECK (kind IN ('FIXTURE', 'TPCH')),
    scale DOUBLE NOT NULL CHECK (scale > 0), created_at TIMESTAMP NOT NULL);
CREATE TABLE active_release (
    slot INTEGER PRIMARY KEY CHECK (slot = 1), release_id VARCHAR, sequence BIGINT NOT NULL,
    epoch BIGINT NOT NULL, token BIGINT NOT NULL, moved_by VARCHAR, holder VARCHAR,
    heartbeat_at TIMESTAMP, updated_at TIMESTAMP,
    CHECK ((release_id IS NULL) = (moved_by IS NULL)
       AND coalesce(moved_by, 'RELEASE_COORDINATOR') = 'RELEASE_COORDINATOR'));
INSERT INTO active_release VALUES (1, NULL, 0, 0, 0, NULL, NULL, NULL, NULL);
CREATE TABLE artifact (
    id VARCHAR NOT NULL CHECK (regexp_full_match(id, 'artifact_[0-9a-f]{32}')), product VARCHAR NOT NULL,
    product_squad VARCHAR NOT NULL, builder_squad VARCHAR NOT NULL, built_by VARCHAR NOT NULL,
    source_id VARCHAR NOT NULL, contract VARCHAR NOT NULL CHECK (regexp_full_match(contract, '[0-9a-f]{64}')),
    engine VARCHAR NOT NULL, inputs VARCHAR NOT NULL, run_urn VARCHAR NOT NULL, build_ms BIGINT NOT NULL,
    created_at TIMESTAMP NOT NULL, dropped_at TIMESTAMP,
    CHECK (builder_squad = product_squad
       AND built_by NOT IN ('CONTRACT_VERIFIER', 'RELEASE_COORDINATOR', 'JANITOR', 'ANALYST')));
CREATE TABLE evidence (
    artifact_id VARCHAR NOT NULL, product VARCHAR NOT NULL, source_id VARCHAR NOT NULL,
    contract VARCHAR NOT NULL, engine VARCHAR NOT NULL, built_by VARCHAR NOT NULL, verified_by VARCHAR NOT NULL,
    schema_ok BOOLEAN NOT NULL, grain_ok BOOLEAN NOT NULL, reconciled BOOLEAN NOT NULL,
    row_count BIGINT NOT NULL, fingerprint VARCHAR NOT NULL, run_urn VARCHAR NOT NULL,
    verified_at TIMESTAMP NOT NULL,
    CHECK (verified_by = 'CONTRACT_VERIFIER' AND verified_by <> built_by
       AND schema_ok AND grain_ok AND reconciled AND row_count >= 0));
CREATE TABLE release (
    id VARCHAR NOT NULL CHECK (regexp_full_match(id, '[0-9a-f]{32}')),
    sequence BIGINT NOT NULL CHECK (sequence > 0), base_id VARCHAR, artifacts VARCHAR NOT NULL,
    run_urn VARCHAR NOT NULL, epoch BIGINT NOT NULL,
    published_by VARCHAR NOT NULL CHECK (published_by = 'RELEASE_COORDINATOR'),
    published_at TIMESTAMP NOT NULL, retired_at TIMESTAMP);
CREATE TABLE run (
    urn VARCHAR NOT NULL, kind VARCHAR NOT NULL, status VARCHAR NOT NULL, requested_by VARCHAR NOT NULL,
    requester_type VARCHAR NOT NULL, agent VARCHAR, squad VARCHAR, products VARCHAR NOT NULL,
    force BOOLEAN NOT NULL, request_key VARCHAR, request_digest VARCHAR, boot_id VARCHAR NOT NULL,
    base_id VARCHAR, release_id VARCHAR, attempts INTEGER NOT NULL, error_code VARCHAR, detail VARCHAR,
    created_at TIMESTAMP NOT NULL, finished_at TIMESTAMP,
    CHECK (kind IN ('RELEASE', 'PRUNE', 'BACKUP', 'INTEGRITY')
       AND status IN ('RUNNING', 'PUBLISHED', 'UNCHANGED', 'SUCCEEDED', 'FAILED')
       AND (status = 'PUBLISHED') = (release_id IS NOT NULL)
       AND (status = 'RUNNING') = (finished_at IS NULL)
       AND (status = 'FAILED') = (error_code IS NOT NULL)
       AND (status NOT IN ('PUBLISHED', 'UNCHANGED') OR kind = 'RELEASE')
       AND (status <> 'SUCCEEDED' OR kind <> 'RELEASE')));
CREATE TABLE run_product (
    run_urn VARCHAR NOT NULL, product VARCHAR NOT NULL, product_squad VARCHAR NOT NULL,
    requested BOOLEAN NOT NULL, requester_is_admin BOOLEAN NOT NULL, requester_squad VARCHAR,
    action VARCHAR NOT NULL, artifact_id VARCHAR,
    CHECK (action IN ('PLANNED', 'BUILT', 'REUSED')
       AND (NOT requested OR requester_is_admin OR coalesce(requester_squad, '') = product_squad)));
```

All tables live in `main`. A schema named like the catalog is ambiguous in DuckDB when the file is `warehouse.duckdb` (`MAPS/prototype.md`); the script above was run on exactly that file name (`LA/l01.out`).

### 3.3 Constraint rules

1. **No key on a table that receives inserts.** After a duplicate-key COMMIT failure the connection cannot even roll back (`EF` F7) and a failed COMMIT ends the process. Uniqueness therefore comes from the single CONTROL thread plus a `SELECT` in the same transaction. Only the pointer has a key, and it never receives an insert after the migration.
2. **At most one multi-column CHECK per table.** With several multi-column CHECKs that share a column, an UPDATE that sets only some of those columns raises `InternalException` and every later statement raises `FatalException` until restart (`LA/l02.out`). One combined CHECK behaved for all 13 UPDATE shapes tried (`LA/l03.out`, part A). Every UPDATE of `run` also keeps `status` in its `SET` list.
3. **Every CHECK is NULL-safe.** A CHECK passes when it evaluates to NULL, so identity rules use `coalesce` or `IS NULL` equalities (`LA/l04.out`).
4. **The pointer is written only in place.** No `RETURNING`, no key column in `SET`, the affected-row count must be 1, and every such write increments `token`. `UPDATE ... RETURNING` on the keyed row is a delete plus insert and failed 5 of 6 commits beside an open reader; in-place swaps failed 0 of 40 (`EF` F1d, F1e). `SET id = id` writes nothing and fences nothing; `token = token + 1` does (`EF` F1c).
5. The identity literals in the script equal the `Agent` values; a test compares them.

### 3.4 Invariants and what protects each

- **I1** The pointer names nothing or one release and only `RELEASE_COORDINATOR` moves it: pointer CHECK; only the coordinator holds `ReleaseRepository`.
- **I2** Every artifact of a release has its table, its catalog row and matching evidence: the proof statement inside the publish transaction.
- **I3** The verifier differs from the builder and the builder belongs to the product's squad: `artifact` and `evidence` CHECKs, guarded evidence insert.
- **I4** An artifact's recorded inputs equal the manifest's artifacts of its dependencies: proof statement, flag `inputs_differ`.
- **I5** Artifact tables never change after their staging commit, and `artifact`, `evidence` and `release` rows change only in `dropped_at` and `retired_at`: the repositories offer no other statement.
- **I6** `sequence` grows by one per release and `token` with every control write: the compare-and-swap statement.
- **I7** A table is dropped only when no active release, pin or running candidate references it: prune algorithm and pin registry.
- **I8** A run gets exactly one final status, and `PUBLISHED` exactly when it names a release: `run` CHECK, guarded status writes.
- **I9** A requested product belongs to the requester's squad unless the requester is an administrator: `run_product` CHECK, `EntitlementUtility`.
- **I10** One process writes the database: sidecar lock and DuckDB lock; epoch lease on `md:`.

### 3.5 Versioning, creation and upgrade

The runner in `migrations/warehouse/__init__.py` mirrors the PostgreSQL one (`migrations/__init__.py:12-60`): contiguous `NNNN_name.sql` from 0001, SHA-256 checksums, a history table `catalog_migration(version, checksum, compatible_with, applied_at)` created by the runner, refusal when the checksum of an applied script differs. The scripts are package data (`"migrations.warehouse" = ["*.sql"]`). Each begins with `-- compatible-with: N`, the oldest code version that can still run on the result.

At startup: an empty database gets every script; an equal history causes no write; pending scripts are applied, each in one CONTROL transaction, after a backup when one of them raises `compatible-with` (file targets); a catalog newer than the code is opened only when its newest `compatible_with` is not above the code's newest version, otherwise exit 78. A database with `verified_artifact` or `active_release` and no `catalog_migration` is a prototype file: exit 78.

## 4. Core algorithms

### 4.0 The transaction primitive

`DuckDBDatabaseUtility.transaction(lane, work, *, timeout=None, after_commit=None)` submits one synchronous function to the lane's pool and awaits it. On the pool thread: a new cursor; `BEGIN`, `work(session)` and `_commit(session)` in one `try`; then `after_commit()` on the same thread; the cursor is closed in `finally`.

- `DuckDBSession` offers `rows`, `one`, `affected` and `execute`. All call `fetchall()`, because a half-fetched cursor stalls checkpointing commits (`MAPS/prototype.md`), and all check a cancel flag first.
- `_commit` is where `transaction` issues `COMMIT`, and the patch point for tests. It sends one statement first, because DuckDB answers `COMMIT` on an aborted transaction without an error while discarding every write; that statement raises instead. When a commit of the warehouse database raises (an `autocommit` statement commits too), or any statement raises `duckdb.InternalException` or `duckdb.FatalException`: `logging.getLogger("warehouse").critical(...)`, then `os._exit(70)` without closing the database. The one exception is `COPY FROM DATABASE` into another database than the one the utility opened, the backup copy of section 8: its failed commit writes nothing to the warehouse and is an ordinary error.
- Any other exception: `ROLLBACK` with `duckdb.Error` suppressed, then re-raise.
- Cancellation and timeouts never abandon a thread and never await a second hop. The awaiting side sets the flag, calls `cursor.interrupt()` unless the session is committing (a per-session lock orders the two), waits for the thread, then raises. An interrupt ends a running statement in about half a second (`EF` F5) and does nothing between statements (`EF` F6), hence the flag. Whether the transaction committed is learnt from the catalog, never from the exception.
- `read(work)` is the same on the READ lane and ends with `ROLLBACK`.

### 4.1 Plan

No writes.

1. `PlanUtility.levels(PRODUCTS)` orders the declared products. A cycle or an unknown dependency raises `PlanError` before anything is staged.
2. One read transaction marks each declared product *current* when the base manifest's artifact has its table, an `artifact` row matching product, source, contract digest, engine and squad, evidence by `CONTRACT_VERIFIER`, and inputs equal to the base manifest's artifacts of its dependencies.
3. Walking the levels, a product is rebuilt when it is not current, or it is requested with `force`, or a dependency is rebuilt (`legacy/warehouse.py:144-145`).
4. Nothing to rebuild and the base manifest's keys equal the declared products: the run ends `UNCHANGED` without prune or publication. Otherwise it continues, also when only the set of declared products changed.

*Crash and retry*: planning writes nothing; a retry plans again from the release that is then active.

### 4.2 Build and verify

WORK lane, one transaction per product. The coordinator takes the levels in order and the products of one level concurrently, each through the builder of the owning squad. `BuilderAgent.run`:

1. Chooses `artifact_<uuid4 hex>` and registers a candidate pin for it under the run, before the table exists.
2. In one transaction under the build timeout: emits `START`; runs `CREATE TABLE {artifact} AS {sql}` with the dependency placeholders filled from the candidate manifest; inserts the `artifact` row with `built_by` set to its own name; calls `VerifierAgent.certify(session, task)` on the same thread and transaction.
3. After COMMIT emits `VERIFIED`. Both lines keep the prototype's format (`legacy/warehouse.py:157,165`).

`certify` checks the schema (`DESCRIBE SELECT * FROM ({reference})` equals `DESCRIBE {artifact}`, else "schema mismatch"), the grain (no duplicate and no NULL grain value, else "duplicate or null grain"), and the reconciliation in one statement without TEMP objects (`unexpected` and `missing` must be 0, else "raw-source reconciliation failed"):

```sql
WITH reference AS MATERIALIZED ({reference})
SELECT (SELECT count(*) FROM (SELECT * FROM {artifact} EXCEPT ALL SELECT * FROM reference)) AS unexpected,
       (SELECT count(*) FROM (SELECT * FROM reference EXCEPT ALL SELECT * FROM {artifact})) AS missing,
       (SELECT count(*) FROM {artifact}) AS row_count,
       (SELECT coalesce(bit_xor(hash(a)), 0) FROM {artifact} AS a) AS fingerprint
```

Then it writes the evidence with a guarded insert that must report exactly one row. The builder comes from the artifact row, not from the caller:

```sql
INSERT INTO evidence
SELECT a.id, a.product, a.source_id, a.contract, a.engine, a.built_by, ?, true, true, true, ?, ?, ?, ?
FROM artifact a
WHERE a.id = ? AND a.built_by <> ? AND a.builder_squad = a.product_squad AND a.dropped_at IS NULL
```

The only identifiers ever placed in SQL text are artifact names matching `^artifact_[0-9a-f]{32}$`.

*Crash and retry*: the table, its artifact row and its evidence commit together or not at all. A crash after COMMIT leaves a verified artifact that no manifest names; prune drops it once no run pins it. A contract failure, a timeout or an out-of-memory error rolls back and fails the run, leaving the active release untouched. A retry stages new names.

### 4.3 Publish

CONTROL lane, one transaction, `ReleaseRepository.publish(session, candidate)`:

1. Fence and compare-and-swap as the first statement:

```sql
UPDATE active_release SET release_id = ?, sequence = sequence + 1, token = token + 1,
       moved_by = 'RELEASE_COORDINATOR', updated_at = ?
WHERE slot = 1 AND release_id IS NOT DISTINCT FROM ? AND epoch = ?
```

   One row: continue. Zero rows: `FencedError` when the epoch moved, otherwise `StaleReleaseError`. A writer on a fresh snapshot with a stale base gets zero rows; an overlapping writer gets `TransactionException`, which maps to stale (`EF` F1a, F1b).
2. Read the new `sequence`.
3. The manifest's keys must equal the declared products.
4. The proof statement returns one row per product and every flag must be false. `table_missing`, `artifact_missing` or `evidence_missing` gives "matching verification evidence or artifact is missing"; `inputs_differ` gives "artifact inputs differ from release manifest":

```sql
WITH expected AS (
    SELECT unnest($products::VARCHAR[]) AS product, unnest($artifacts::VARCHAR[]) AS artifact_id,
           unnest($contracts::VARCHAR[]) AS contract, unnest($inputs::VARCHAR[]) AS inputs,
           unnest($squads::VARCHAR[]) AS squad, unnest($builders::VARCHAR[]) AS builder)
SELECT x.product, t.table_name IS NULL AS table_missing, a.id IS NULL AS artifact_missing,
       e.artifact_id IS NULL AS evidence_missing, a.id IS NOT NULL AND a.inputs <> x.inputs AS inputs_differ
FROM expected x
LEFT JOIN duckdb_tables() t ON t.table_name = x.artifact_id
     AND t.database_name = current_database() AND t.schema_name = 'main'
LEFT JOIN artifact a ON a.id = x.artifact_id AND a.product = x.product AND a.source_id = $source
     AND a.contract = x.contract AND a.engine = $engine AND a.product_squad = x.squad
     AND a.built_by = x.builder AND a.dropped_at IS NULL
LEFT JOIN evidence e ON e.artifact_id = a.id AND e.product = a.product AND e.source_id = a.source_id
     AND e.contract = a.contract AND e.engine = a.engine AND e.built_by = a.built_by
     AND e.verified_by = 'CONTRACT_VERIFIER'
ORDER BY x.product
```

5. Insert the `release` row and write the `run_product` rows.
6. Guarded finish, which must report one row or the transaction rolls back: `UPDATE run SET status = 'PUBLISHED', release_id = ?, finished_at = ? WHERE urn = ? AND status = 'RUNNING'`.
7. COMMIT. Then `after_commit`, on the same thread and under the pin lock: make the release active in `ReleaseIndex`, drop the run's candidate pins, log one line naming the new release and the one it replaced.

*Crash and retry*: before COMMIT the old release stays and the run is later reported interrupted. After COMMIT the new release and the `PUBLISHED` status are durable together, and the index is rebuilt from the catalog at start. A worker cancelled while publishing issues the guarded failure write afterwards (section 5.4); zero rows means the publication landed. A stale refusal causes one re-plan and rebuild on the current release, then `STALE_BASE`.

### 4.4 Read with pins

READ lane, `AnalystAgent.run(ReadTaskDTO)`:

1. Under the pin lock, resolve the release in `ReleaseIndex` (the active one, or the named one if it is still retained) and register a pin. No release: 503. Not retained: 404. Product absent: 404.
2. One read transaction. Its first statement re-reads the release row, which takes the snapshot; then `DESCRIBE`, `count(*)` and `SELECT * FROM {artifact} ORDER BY ALL LIMIT ? OFFSET ?`.
3. Drop the pin in `finally`.

Two defences: the pin keeps prune away, and a transaction that began before a drop still reads the dropped table (`EF` F2; `LA/l03.out`, part D). *Crash*: reads write nothing.

### 4.5 Prune

CONTROL lane, one transaction, `JanitorAgent.run(PruneTaskDTO)`:

1. Fence: `UPDATE active_release SET token = token + 1 WHERE slot = 1 AND epoch = ?` must report one row. Settle interrupted runs (section 5.5).
2. List the tables the catalog knows: `artifact` rows with `dropped_at IS NULL` and a matching id, joined to `duckdb_tables()` in `main`. Uncommitted staged tables are not listed (`LA/l03.out`, part D).
3. Re-read the pointer and the active manifest inside the transaction.
4. Under the pin lock: shrink `ReleaseIndex` to the active release plus the pinned ones and copy the pins. Keep the artifacts of the active manifest, of pinned releases, and the candidate pins.
5. `DROP TABLE` every listed table that is not kept and set `dropped_at`; set `retired_at` on releases that left the index; delete finished journal rows beyond the newest 10,000 and catalog rows dropped or retired for longer than the audit retention.
6. COMMIT and log one line with the count. Afterwards, outside the lock and the transaction, try `CHECKPOINT` on the MAINTENANCE lane. It is refused while an older reader is open (`EF` F2); the next prune tries again.

Three orderings hold (`MAPS/prototype.md`): a name is pinned before its table exists; a reader pins under the lock that prune takes; prune lists tables before it reads pins. Unlike RUN's latest text, builds are pinned, since prune can overlap a build here; a candidate pruned after its run ended is refused publication. Prune runs before every build of a run, on schedule and on request, and never at start when a release exists. Storage is bounded to the active release, the release it replaced or the last failed attempt, and pinned releases.

*Crash and retry*: DROP is transactional. Before COMMIT nothing is lost; after it the catalog marks the drops. Prune is idempotent.

### 4.6 The 19 prototype tests and their equivalents

All are in `tests/test_warehouse_core.py` under the same names, driven through `IAgent.run` on the `tpch_crew` fixture (TPC-H 0.01 with a published base release, as `legacy/test_warehouse.py:27-33`) that admits a journal row for each stepwise candidate.

| Test | How the equivalent drives it |
|---|---|
| `test_stale_dependency_race_recovers_and_reader_stays_pinned` | SALES candidate with `force`; a SHARED release publishes first: `StaleReleaseError`; `model_copy` onto the new base: "inputs differ"; a rebuild publishes; the pinned old release still reads |
| `test_independent_squads_have_concurrent_transactions` | `Barrier(2)` in the events sink at the `START` lines of the Sales and Fulfillment builders |
| `test_failed_contract_keeps_previous_release` | `patch.dict(PRODUCTS)` with `sum(net) + 1`: `ContractError`, "raw-source reconciliation" |
| `test_interrupted_build_recovers_after_reopen` | the sink raises at `VERIFIED` of SHARED, after its commit; crew reopened; build and publish succeed |
| `test_process_exit_before_publish_keeps_previous_release` | a child calls `os._exit(42)` inside a build transaction; reopened: same release, run reported `INTERRUPTED` |
| `test_unverified_artifact_cannot_publish` | a candidate naming a well-formed unknown artifact: "verification evidence" |
| `test_invalid_scale_never_opens_database` | `Settings` with scale 0, -1, nan, inf: `ValueError` "finite and positive"; no file |
| `test_competing_publishers_have_one_winner` | two `PublishTaskDTO` on one base awaited together: one `ReleaseDTO`, one `StaleReleaseError`; the raw two-connection overlap is in the engine tests |
| `test_failure_after_pointer_update_rolls_back_release` | `_commit` patched to raise `InterruptedError` before COMMIT: one release; the candidate then publishes |
| `test_contract_upgrade_rebuilds_impacted_products` | a comment added to SHARED's SQL changes its digest: every product gets a new artifact |
| `test_reader_samples_pinned_schema_after_contract_change` | REPORT's column renamed with a new grain; the pinned release keeps its schema and sample |
| `test_contract_rejects_independent_schema_and_grain_faults` | four SQL wrappers give the three fragments; evidence count stays `len(PRODUCTS)` |
| `test_missing_verified_table_cannot_publish` | the candidate's SALES table dropped on the CONTROL lane: "artifact is missing" |
| `test_missing_base_table_rebuilds_its_descendants` | base SALES table dropped; an unforced run rebuilds SALES and REPORT, not SHARED |
| `test_invalid_dependency_graph_does_not_stage_artifacts` | cyclic and unknown dependencies: `PlanError`, "Cycle or unknown dependency"; no new artifact |
| `test_process_exit_on_both_sides_of_publication_commit` | a child patches `_commit` to exit before or after the real COMMIT; reopened release count 1 or 2 |
| `test_concurrent_reader_sessions_remain_consistent` | four reader tasks during six publications; each read comes from one release; release count 7 |
| `test_duckdb_memory_exhaustion_leaves_release_readable` | `SET memory_limit = '16MB'` on the held instance (RUN: 2MB fails before any build): a build starts, the run fails `RESOURCE_EXHAUSTED`, evidence count unchanged, reads work, a retry succeeds after the reset |
| `test_all_months_match_an_independent_python_oracle` | a Python oracle over `orders` and `lineitem` against the analyst read of REPORT |

## 5. Multi-agent system

### 5.1 Agents, capabilities and squads

| `Agent` value | Class | Holds | May do |
|---|---|---|---|
| `SHARED_MODELS_BUILDER`, `SALES_BUILDER`, `FULFILLMENT_BUILDER`, `REPORTING_BUILDER` | subclasses of `BuilderAgent`, one squad each | `ArtifactRepository`, the verifier | stage artifacts of its own squad's products |
| `CONTRACT_VERIFIER` | `VerifierAgent` | `EvidenceRepository` | write evidence; audit a release |
| `RELEASE_COORDINATOR` | `CoordinatorAgent` | `ReleaseRepository`, `RunRepository`, the builders, the janitor | plan, dispatch, publish, finish runs |
| `JANITOR` | `JanitorAgent` | `PruneRepository`, `RunRepository` | prune, back up |
| `ANALYST` | `AnalystAgent` | `ReaderRepository` | pinned reads |

Products map to squads as the prototype's owners did (`legacy/products.py:16-106`): `line_financials` to `SHARED_MODELS`, `daily_region_sales` to `SALES`, `daily_shipmode_performance` to `FULFILLMENT`, `monthly_commercial_summary` to `REPORTING`.

### 5.2 Task protocol

`IAgent.run(request) -> DTO` (`abstractions/agent.py:9`) is the entry point in production and in tests. Tasks are frozen DTOs and an agent rejects any other type.

- **Coordinator**: `ReleaseTaskDTO(run_urn, products, force)` returns `RunResultDTO` and is a whole run (plan, prune, build, publish, stale retry). `CandidateTaskDTO(run_urn, base, products, force)` returns `CandidateDTO(run_urn, base_id, artifacts)`. `PublishTaskDTO(candidate)` returns `ReleaseDTO(id, sequence, artifacts)`.
- **Builder**: `BuildTaskDTO(run_urn, product, inputs, source_id)` returns `BuildResultDTO(product, artifact_id, rows, build_ms)`.
- **Verifier**: `AuditTaskDTO(run_urn)` returns `AuditResultDTO(faults)`. `certify(session, CertifyTaskDTO)` is its synchronous step inside the builder's transaction.
- **Janitor**: `PruneTaskDTO(run_urn)` returns `PruneResultDTO(tables, releases)`; `BackupTaskDTO(run_urn)` returns `BackupResultDTO(path, bytes)`.
- **Analyst**: `ReadTaskDTO(product, release_id, limit, offset)` returns `ReadResultDTO`.

A whole run is composed of the candidate and publish steps, so the 19 equivalents exercise the code that production runs. Build events go through `BuildEventsUtility`; its sink defaults to `logging.getLogger("warehouse").info`.

### 5.3 Runtime

`ReleaseWorker` has two slots, one for release runs and one for maintenance runs, each a task fed by a queue of one.

- **Admission** is one CONTROL transaction awaited through `asyncio.shield`: settle interrupted runs; look up the idempotency key (same digest, return that run; another digest, 409); check the slot in the journal (a `RUNNING` row of that kind gives 409 before anything is built); insert `run` and the requested `run_product` rows; mark the run as held; COMMIT; enqueue in `after_commit`. A cancelled request leaves either no row or a row that will execute.
- **Dispatch**: the worker awaits `CoordinatorAgent.run(ReleaseTaskDTO)` under the run timeout. The coordinator awaits the janitor, then per level the builders with `asyncio.gather`. The two WORK threads bound the concurrency.
- **Timeouts**: `WAREHOUSE_BUILD_TIMEOUT_SECONDS` per product and `WAREHOUSE_RUN_TIMEOUT_SECONDS` per run, with the codes `BUILD_TIMEOUT` and `RUN_TIMEOUT`.
- **Retries**: one, and only on a stale base.
- **No queue**: a second run gets 409, as RUN requires. Starvation is prevented otherwise: a run that finds everything current ends `UNCHANGED` at once, `force` is reserved for administrators, `RUN_CREATE` is rate limited and maintenance has its own slot.

### 5.4 Run journal

A run is `RUNNING` and then exactly one of `PUBLISHED` or `UNCHANGED` (release runs), `SUCCEEDED` (maintenance) or `FAILED`. Failure codes: `CONTRACT_FAILED`, `BUILD_FAILED`, `RESOURCE_EXHAUSTED`, `BUILD_TIMEOUT`, `RUN_TIMEOUT`, `STALE_BASE`, `FENCED`, `PUBLICATION_REFUSED`, `PRUNE_FAILED`, `BACKUP_FAILED`, `INTEGRITY_FAILED`, `SHUTDOWN`, `INTERRUPTED`, `INTERNAL`. Every status write is guarded and must report one row, for example `UPDATE run SET status = 'FAILED', error_code = ?, finished_at = ? WHERE urn = ? AND status = 'RUNNING'`. `detail` holds at most 500 characters built from a fixed fragment and a product name.

### 5.5 Failure and recovery

- A failed step raises a warehouse exception. The worker maps it to a code and issues the guarded failure write on the CONTROL lane, shielded.
- The settle step, first in every admission and prune, fails the `RUNNING` rows of another boot (`INTERRUPTED`) and those of this boot that the worker does not hold.
- Candidate pins live in memory under their run. They go with the run or the process, which makes the staged artifacts prunable.

### 5.6 Fence and lease

On a file, the sidecar lock and DuckDB's own lock give exclusivity. The sidecar is needed because the owner's own open and close of the database file drops DuckDB's lock (`EF` F4, F4b); sizes therefore come from `PRAGMA database_size`, `os.stat` and `os.statvfs`. `epoch` stays 0.

On `md:`, allowed only with `WAREHOUSE_ALLOW_MOTHERDUCK=1`, there is no file lock. Startup commits a probe on a scratch table, then takes the lease: `UPDATE active_release SET epoch = epoch + 1, token = token + 1, holder = ?, heartbeat_at = ? WHERE slot = 1 AND epoch = ?`. A foreign heartbeat younger than 60 s makes startup exit 75, so the unit's restart loop is the standby; `WAREHOUSE_FORCE_TAKEOVER=1` overrides. A heartbeat every 15 s increments `token`. A failed heartbeat, or a fence that reports zero rows, sets the gate to `FENCED` and exits 75. Locally, across 90 ordered pairs of these statements, one side of every overlapping pair was refused and a holder of an old epoch always was (`LA/l03.out`, part B). On MotherDuck itself all of this is UNVERIFIED.

### 5.7 Where separation of duties is enforced

1. **Composition**: `compose_crew` hands each agent only the repositories of section 5.1; a test inspects them.
2. **Repositories**: `EvidenceRepository` takes the builder from the artifact row inside the insert; `ReleaseRepository` writes the literal `RELEASE_COORDINATOR`; `ArtifactRepository` writes the calling builder's name and squad. Wrong-actor tests call each repository as another identity.
3. **Catalog**: the CHECKs of section 3.2 reject a self-certified artifact, a builder of another squad, a privileged name as builder, another mover and a requested product of another squad.
4. **Publication**: the proof statement requires builder, squad and verifier to match for every product.

### 5.8 External agents

External AI agents use the MCP worker, which signs a person in and calls the API with the three agent headers (`constants/middleware/agent.py:14-18`). Only the four builders and `ANALYST` can have credentials: `AgentConfigurationDTO` gains a validator that rejects `RELEASE_COORDINATOR`, `CONTRACT_VERIFIER` and `JANITOR` (`dtos/configuration/auth/agent.py:47`). Per-product authorisation is `EntitlementUtility.authorise(principal, products, force)`. Through an agent, every product must belong to the agent's squad, `force` is refused, and the person must be an administrator or carry that squad in the `squads` claim. Without an agent, an engineer needs the squad claim and an administrator may request anything.

No LLM is called anywhere. A test asserts that no module under `agents/`, `repositories/warehouse/` or `utilities/warehouse/` imports `utilities.llm` or `services.llm`.

## 6. HTTP API

### 6.1 Operations

Paths are `APIPathDTO` constants in the house form (`constants/api/path.py:15-24`). Responses are `Envelope` (`orchestrator/api/v1/upload.py:16-34`).

| Operation | Method and path | Request DTO | Status | User types | Agent access | Tag |
|---|---|---|---|---|---|---|
| `PRODUCT_LIST` | GET `/api/v1/product/list` | `ProductListRequestDTO` | 200 | ADMIN, ENGINEER, ANALYST | `EXTERNAL_READ` | PRODUCT |
| `PRODUCT_FETCH` | GET `/api/v1/product/{name}/fetch` | `ProductFetchRequestDTO(name, release, limit, offset)` | 200 | all three | `EXTERNAL_READ` | PRODUCT |
| `RELEASE_FETCH` | GET `/api/v1/release/fetch` | `ReleaseFetchRequestDTO` | 200 | all three | `EXTERNAL_READ` | RELEASE |
| `RUN_CREATE` | POST `/api/v1/run/create` | `RunCreateRequestDTO(request_urn, products, force)` | 202 | ADMIN, ENGINEER | `BUILDER_WRITE` | RUN |
| `RUN_FETCH` | GET `/api/v1/run/{urn}/fetch` | `RunFetchRequestDTO(urn, wait_seconds)` | 200 | ADMIN, ENGINEER | `BUILDER_READ` | RUN |
| `RUN_LIST` | GET `/api/v1/run/list` | `RunListRequestDTO(limit, offset, status, kind)` | 200 | ADMIN, ENGINEER | `BUILDER_READ` | RUN |
| `MAINTENANCE_CREATE` | POST `/api/v1/admin/maintenance/create` | `MaintenanceCreateRequestDTO(request_urn, kind)` | 202 | ADMIN | `NOT_ALLOWED` | MAINTENANCE |

Response DTOs: `ProductListResponseDTO` (products with squad, dependencies, grain and active artifact), `ProductFetchResponseDTO` (release, sequence, artifact, row count, columns, rows, limit, offset), `ReleaseFetchResponseDTO` (id, sequence, base, published_at, artifacts), `RunResponseDTO` (urn, kind, status, products, force, base, release, error code, attempts, timestamps, per-product actions; `detail` for administrators), `RunListResponseDTO`.

Error statuses, all with fixed messages: 400 malformed; 401; 403 for user type, agent access, `SQUAD_FORBIDDEN`, `FORCE_FORBIDDEN`; 404 `PRODUCT_NOT_FOUND`, `RELEASE_NOT_RETAINED`, `RUN_NOT_FOUND`; 409 `RUN_IN_PROGRESS`, `IDEMPOTENCY_MISMATCH`; 413; 422 validation, including an unknown product in a body and an oversized window; 429; 503 `NO_RELEASE`, `WAREHOUSE_BUSY`, `WAREHOUSE_UNAVAILABLE`.

### 6.2 Agent access

`EXTERNAL_READ` is `AgentAccessDTO(action=READ, blocked={RELEASE_COORDINATOR, CONTRACT_VERIFIER, JANITOR})`. `BUILDER_READ` and `BUILDER_WRITE` block `ANALYST` as well. An agent also needs the tag and the access flag in its credential (`utilities/agent_tool.py:38-46`).

### 6.3 Request path

One class and one registry key per operation at each layer. The controller binds the request DTO (`Depends(OrchestratorDependency(KEY))`, `@api(APIDefinition.KEY)` on `handle`); the orchestrator builds the envelope; the service builds the `PrincipalDTO` from the request context (`USER_URN`, `USER_TYPE_CODE`, `AGENT` and the `squads` claim in `CLAIMS`, `constants/context.py:7-17`), checks entitlement and calls `AnalystAgent.run`, `ReleaseWorker.admit` or the journal reads. `PRODUCT_LIST` and `RELEASE_FETCH` are answered from `ReleaseIndex` and `PRODUCTS` without touching DuckDB.

### 6.4 Asynchronous runs and idempotency

`RUN_CREATE` and `MAINTENANCE_CREATE` answer 202 once admission has committed, with the run `RUNNING`. Clients poll `RUN_FETCH`. `wait_seconds` (0 to 25) holds the request on an `asyncio.Condition` of the worker until the run ends; at most 64 requests wait, later ones are answered at once, and none holds a DuckDB resource.

Idempotency uses the body field `request_urn`, a UUID, because the MCP backend and the simulation client send a random `Idempotency-Key` header with every call (`mcp_server/backend.py:69`, `utilities/simulation/client.py:96-102`). The journal stores the SHA-256 of subject, agent and `request_urn` as `request_key`, and the digest of the canonical body as `request_digest`.

An empty `products` list means all declared products and is for administrators. A caller who is not an administrator names products of exactly one squad, which becomes `run.squad`. Runs are visible to administrators and to callers of that squad; others get 404. A run an administrator starts without an agent has no squad, whatever it names, so only administrators see it.

### 6.5 Pagination and row limits

`RunListRequestDTO` extends `IPageRequestDTO` (`dtos/request/page.py:8-12`): `limit` 1 to 100, default 20; `offset` at most 10,000; newest first. `PRODUCT_FETCH`: `limit` 1 to 1,000, default 100; `offset + limit` at most 10,000, else 422; `release` must match `^[0-9a-f]{32}$`. A client that pages keeps its `release`; once prune has retired it the answer is 404 and the client starts over. `products` holds at most 32 unique declared names. Body limits: `APISize.RUN_CREATE` 4 KiB, `APISize.MAINTENANCE_CREATE` 1 KiB.

**Row values.** A product read returns values that JSON can carry and that do not change between calls: a decimal as its string form, date, time and timestamp values in ISO 8601 form, binary values in hexadecimal, NULL as null; integers, floats, booleans and strings pass unchanged. The conversion lives with the read DTOs.

**Read timeout.** A product read runs under `WarehouseLimit.READ_TIMEOUT_SECONDS` (30). A read that exceeds it is interrupted and answered 503 `WAREHOUSE_BUSY`.

## 7. Configuration

`Settings` (`configurations/runtime.py`) loses `scanner_socket`, `document_read`, `max_concurrent_uploads` and `bucket` with their variables (`CLAMD_SOCKET`, `DOCUMENT_SCAN_POLICY`, `WAREHOUSE_DOCUMENT_READ`, `MAX_CONCURRENT_UPLOADS`, `STORAGE_BUCKET`). Changed and new fields, as field (variable, default): rule.

- `environment` (`WAREHOUSE_ENV`, `development`): `production` or `development`.
- `local_directory` (`WAREHOUSE_LOCAL_DIR`, `.local/warehouse`): replaces `LOCAL_DOCUMENT_DIR`.
- `warehouse_database` (`WAREHOUSE_DATABASE`, `<local_directory>/warehouse.duckdb`): a path (`os.fspath`, else `TypeError`) or `md:<name>`.
- `warehouse_allow_motherduck`, `warehouse_force_takeover` (`WAREHOUSE_ALLOW_MOTHERDUCK`, `WAREHOUSE_FORCE_TAKEOVER`, false): the first is needed for `md:`; the second applies only there.
- `warehouse_source` (`WAREHOUSE_SOURCE`, `FIXTURE`): `FIXTURE` or `TPCH`.
- `warehouse_scale` (`WAREHOUSE_SCALE`, 0.01): finite and positive, checked before anything opens.
- `warehouse_threads` (`WAREHOUSE_THREADS`, 2): 1 to 64.
- `warehouse_memory_limit` (`WAREHOUSE_MEMORY_LIMIT`, empty, the engine default): such as `8GB`; explicit in production.
- `warehouse_build_timeout_seconds`, `warehouse_run_timeout_seconds` (`WAREHOUSE_BUILD_TIMEOUT_SECONDS`, `WAREHOUSE_RUN_TIMEOUT_SECONDS`, 900, 3600): at least 1; the run timeout at least the build timeout.
- `warehouse_prune_interval_seconds`, `warehouse_backup_interval_seconds`, `warehouse_integrity_interval_seconds` (`WAREHOUSE_PRUNE_INTERVAL_SECONDS`, `WAREHOUSE_BACKUP_INTERVAL_SECONDS`, `WAREHOUSE_INTEGRITY_INTERVAL_SECONDS`, 3600, 86400, 21600): 0 disables; the backup interval must be 0 on `md:`.
- `warehouse_backup_directory` (`WAREHOUSE_BACKUP_DIR`, `<database directory>/backups`): absolute in production.
- `warehouse_backup_keep` (`WAREHOUSE_BACKUP_KEEP`, 3): 1 to 30.
- `warehouse_audit_retention_days` (`WAREHOUSE_AUDIT_RETENTION_DAYS`, 400): at least 1.

`HOST`, `PORT`, `JWT_*`, `METRICS_TOKEN`, `DATABASE_URL`, `MONGO_URL`, `REDIS_URL` and `RATE_LIMIT_REDIS_URL` keep their names. `MOTHERDUCK_TOKEN` is read by DuckDB itself, never by `Settings`, and is never logged.

**Production** (`WAREHOUSE_ENV=production`) requires the signing keys as today (`configurations/runtime.py:45-61`), `METRICS_TOKEN`, `WAREHOUSE_STAGE`, an absolute `WAREHOUSE_DATABASE` or an allowed `md:` name, and an explicit `WAREHOUSE_MEMORY_LIMIT`. There is no default: RUN measured 4.1 to 4.3 GB resident for a scale 1 refresh. `DATABASE_URL` and the shared Redis are no longer required (`configurations/runtime.py:43-44`, `scripts/verify_release.py:34-41`).

**The rename**: distribution `verified-warehouse`; scripts `warehouse-api`, `warehouse-simulate`, `warehouse-agent-key`, `warehouse-token`, `warehouse-init`, `warehouse-demo`; every `LATTICE_` variable becomes `WAREHOUSE_` (`WAREHOUSE_ENV`, `WAREHOUSE_STAGE`, `WAREHOUSE_INGRESS_URL`, `WAREHOUSE_CONFIG_DIR`, `WAREHOUSE_TEST_DATABASE_URL`, `WAREHOUSE_TEST_REDIS_URL`); headers `x-warehouse-stage` and `x-warehouse-release`; marker `warehouse-release.sha256`; JWT issuer `warehouse` and audience `warehouse-api` (`utilities/security/jwt.py:38-39`); Mongo database `warehouse` (`constants/mongo.py:18`); MCP name `warehouse` (`constants/mcp.py:23`); history table `public.warehouse_migrations`; metric prefix `warehouse_`.

Entry points load only an explicit or current-directory `.env`. The bare `load_dotenv()` at `main.py:10`, `migrations/__main__.py:37`, `scripts/prune_logs.py:47` and `scripts/provision_blacklist.py:20` walks up to a parent's file; all become `load_dotenv(Path.cwd() / ".env")`, as `mcp_server/__main__.py:46` already is.

## 8. Operations

**Service unit** `deploy/warehouse.service`: `ExecStart=/srv/warehouse/current/bin/python -I -m main`, `EnvironmentFile=/etc/warehouse/runtime.env`, `StateDirectory=warehouse` (database, lock and backups under `/var/lib/warehouse`), `Restart=on-failure`, `RestartSec=3`, `RestartPreventExitStatus=78`, a start limit of 5 in 300 s, `TimeoutStopSec=55`. `main.run()` maps `SIGTERM` to `signal.default_int_handler`, builds `uvicorn.Config(app, workers=1, proxy_headers=False, access_log=False, timeout_graceful_shutdown=45)`, runs `CoordinatorServer(uvicorn.Server)` and catches `KeyboardInterrupt`. uvicorn re-raises the signal after its shutdown: measured, status -15 without the mapping and 0 with it, the lifespan closing in both (`LA/l05.out`). While `started` is false, `handle_exit` restores the default action and re-sends the signal. `WEB_CONCURRENCY` is ignored with a warning. `deploy/warehouse-mcp@.service` reads `/etc/warehouse/mcp-%i.env` and runs from `/srv/warehouse-mcp/%i/current`. The prune timer keeps pruning access logs; its allow-list (`scripts/timer_metrics.py:11,36`), its test parameter (`tests/test_monitoring.py:60`) and the alert expression (`deploy/monitoring/warehouse.rules.yml:130-132`) change to `prune` alone, together.

**In-process maintenance**: `MaintenanceScheduler` ticks every 30 s and admits due runs as the system principal. Nothing is due at start.

- *Prune*: section 4.5.
- *Backup*, file targets only, MAINTENANCE lane: `ATTACH '<dir>/warehouse-<stamp>.duckdb.partial' AS backup_target`, `COPY FROM DATABASE <current> TO backup_target`, `DETACH backup_target`, each in an `autocommit` call of its own and the detach in the caller's `finally`; a `duckdb.Error` of the first two is `BACKUP_FAILED`. An existing `<partial>.wal` after the detach means the copy is not whole (measured: a checkpoint that fails on a full volume leaves the data in that log and `DETACH` raises nothing): both files are removed and the run fails `BACKUP_FAILED`. Then a child process (`python -I -m scripts.verify_backup`) opens the copy read-only and runs the integrity queries, the copy is renamed, and copies beyond `WAREHOUSE_BACKUP_KEEP` are removed. Measured with a reader open and under lock-down (`LA/l03.out`, part E). On `md:` the run fails `BACKUP_FAILED`.
- *Integrity*, `VerifierAgent.run(AuditTaskDTO)`: the pointer joins a release; every artifact of the active manifest has its table, row, evidence and matching inputs; identifiers match their patterns; no table named like an artifact lacks a catalog row; and the row count and fingerprint of every artifact table, recomputed with the expression `certify` uses, equal those in its evidence. A fault fails the run and raises an alert. Readiness is unaffected.

**Engine settings**: `threads` and `memory_limit`; in production on a file also `allowed_directories` (database, backup and temp directories), `enable_external_access = false` and `lock_configuration = true` (`LA/l03.out`, part G). The TPC-H extension is loaded only inside source generation.

**Readiness** (`controllers/health/routes.py:19-40`): block list ready, `state.logs.ready()` and, when the app has a warehouse, gate `ACTIVE` with an active release and `SELECT 1` on the reserved READ thread, all inside the existing 3 s budget.

**Metrics** (`utilities/metrics.py`): the upload and scanner counters (`:12-14,19-20`) give way to `runs_started`, `runs_published`, `runs_unchanged`, `runs_failed`, `run_conflicts`, `contract_failures`, `stale_publications`, `tables_pruned`, `backups`, `maintenance_failures`, `integrity_failures`, `read_rejections`, `fence_failures`. Gauges: `warehouse_active_release_sequence`, `warehouse_active_release_age_seconds`, `warehouse_gate_state`, `warehouse_run_in_progress`, `warehouse_database_bytes`, `warehouse_wal_bytes`, `warehouse_disk_free_bytes`, `warehouse_artifact_tables`, `warehouse_pins`, `warehouse_last_success_timestamp_seconds{kind}`.

**Alerts** (`deploy/monitoring/warehouse.rules.yml`): the generic alerts are renamed; the four upload and scanner alerts (`:41-67`) go; new are `WarehouseNoActiveRelease`, `WarehouseRunFailing`, `WarehouseRunStuck`, `WarehousePublicationRateHigh`, `WarehousePruneOverdue`, `WarehouseBackupOverdue`, `WarehouseIntegrityFailed`, `WarehouseDiskLow`, `WarehouseRestartLoop`.

**Release bundle and controller** (`deploy/build.sh`, `deploy/release.py`): renamed roots and wheel glob `verified_warehouse-*.whl`; PostgreSQL migrations run only when `DATABASE_URL` is set; the fixed 60 s activation wait (`scripts/verify_release.py:146`) becomes `--activation-seconds` (scale 1 here: 12.9 s generation, 5.9 s first release); before a rollback the controller runs `scripts.init --check` with the previous build and stops when that build cannot open the catalog (`deploy/release.py:117-139`); MCP actions take `--agent`. Preflight builds the app with `open_warehouse=False`. Smoke reads the active release and starts one unforced run.

**CI** (`.github/workflows/checks.yml`): the `pg_dump` step (`:94-102`) goes; a step installs the TPC-H extension and sets `WAREHOUSE_TEST_REQUIRE_TPCH=1`; the adversarial suite runs 20 times. GitHub Actions, promtool and systemd are UNVERIFIED here.

**Runbooks** (`docs/warehouse.md`): bootstrap with `warehouse-init`; a failed run by error code; exit 70; exit 75 and a held lock; exit 78; restore from a backup; access-log backups; disk full; catalog rollback; MotherDuck takeover.

## 9. Security

### 9.1 Threat model: threats and their controls

- *Unauthenticated caller*: every warehouse operation needs a JWT; only `/health`, `/ready` and the token-guarded `/metrics` are open.
- *A person acts outside their role or squad*: user types per operation, `EntitlementUtility`, the `run_product` CHECK.
- *A prompt-injected external agent*: it reaches only the seven operations, bound to one squad, without `force` or maintenance, rate limited; it cannot name SQL, tables or files.
- *A stolen agent key*: useless without the MCP key and a person's token.
- *A privileged agent name used over the network*: the three in-process names cannot be configured and are blocked in every definition.
- *A builder forges evidence, or anyone moves the pointer*: repositories by writer, catalog CHECKs, proof at publication.
- *SQL injection and file access*: no caller-supplied SQL; product names are looked up in `PRODUCTS`; the only interpolated identifiers match the artifact pattern; values are bound; production lock-down.
- *A second writer*: sidecar lock, DuckDB lock, fence.
- *Exhaustion*: the limits of section 9.3.

### 9.2 Authorisation matrix

| Operation | ADMIN | ENGINEER | ANALYST | builder agents | `ANALYST` agent |
|---|---|---|---|---|---|
| product list, product read, release read | yes | yes | yes | yes | yes |
| run create | any product, `force`, empty list | own squad's products | 403 | the agent's squad's products, never `force` | 403 |
| run read and list | all runs | own squad's runs | 403 | the agent's squad's runs | 403 |
| maintenance create | yes | 403 | 403 | 403 | 403 |

An agent call is allowed only when the person's column and the agent's column both allow it. Product ownership is in section 5.1; descendants of a requested product are rebuilt by their own squad's builder. `tests/test_warehouse_authorization.py` generates the matrix from `APIS` and `Agent` and fails on any undecided pair.

### 9.3 Input validation and limits

Request DTOs forbid extra fields. Product names are checked against the declared products, release and artifact ids against their patterns, run identifiers as UUIDs. Limits: body sizes and windows (section 6.5), rate rules (2.4), read permits and backlog (1.3), 64 long-poll waiters, one run per slot, the build and run timeouts, the engine's memory limit and threads. Permissions are checked before the body is read, as the middleware order already ensures.

### 9.4 Log hygiene

Error responses carry fixed text and a code. SQL text, engine messages, tokens and keys appear in no response; the journal's `detail` is shown to administrators only. Logs carry the run urn, product, artifact and error class. `Settings` keeps secrets out of `repr` (`configurations/runtime.py:13-25`).

## 10. Test strategy

pytest in the scaffold's flat style. `tests/warehouse_fixtures.py` provides `crew` (a FIXTURE warehouse in `tmp_path`), `tpch_crew` (a copy of a session-scoped TPC-H 0.01 template; skipped without the extension unless `WAREHOUSE_TEST_REQUIRE_TPCH=1`), `warehouse_app` and tokens per user type and squad.

Per layer, in `tests/test_warehouse_<name>.py`:

- *Engine* (`engine`): the facts of `EF` and `LA` (listed in `tasks.md` 3.1) as tests, parametrised by target; `WAREHOUSE_TEST_MOTHERDUCK=md:<name>` adds MotherDuck.
- *Catalog* (`catalog`): every CHECK with its NULL variant; every repository UPDATE shape on the packaged script; the runner.
- *Database utility* (`database`): lanes, cancellation, timeouts, the sidecar lock, a second process, exit 70 in a child.
- *Utilities* (`utilities`): plan levels, the digest for every part of a definition, entitlement, pins and index.
- *Repositories* (`repositories`): each statement, and each repository called as the wrong actor.
- *Agents* (`core`, `hardening`): the 19 equivalents; RUN's other tests keep RUN's names (`tasks.md` 11.1).
- *Worker* (`worker`): admission, idempotency, slots, settle, timeouts, stale retry, shutdown.
- *Lifecycle and operations* (`lifecycle`, `operations`): start without writing, first release, exit statuses, SIGTERM, one worker; backup, integrity, scheduler, readiness, metrics, `test_demo_runs_from_a_fresh_database`.
- *HTTP* (`api`, `authorization`, and `tests/test_api_contract.py`): every operation and error status; the matrix; the generic guards re-homed from `tests/test_upload.py`.

**Simulation.** The simulation app gets a FIXTURE warehouse in its temporary directory, so its lifespan publishes a first release. `WarehouseJourney`: sign-in required; list products; read the release; read a product; unknown product 404; start a forced run (202); fetch it with `wait_seconds` until `PUBLISHED`; repeat the request and get the same run; list runs; start a prune; an engineer of another squad gets 403. `AgentJourney` sends the three agent headers: a builder reads and starts a run for its squad, and the analyst agent is refused. Strict mode must report no uncovered operation.

**Adversarial plan** (`tests/test_warehouse_adversarial.py`, `tests/test_warehouse_crash.py`):

- *Races*: publish against prune against 8 readers for 150 rounds, then the audit of `LA/l03.out` part C; prune during a build; two admissions at once, one 409; a request cancelled during admission; a read pinned while its release is pruned.
- *Crash points*: a child killed with `os._exit` after the admission commit, after a staging commit, before and after the publish COMMIT, inside prune and before the backup rename; on reopening there is a complete release, a consistent journal and a bounded set of tables. A COMMIT that raises gives exit 70. `kill -9` during a run.
- *Hostile input*: product and release names with quotes, semicolons, `../`, NUL and 10 kB of text; negative and huge windows; 33 products; extra fields; a 5 KiB body without a token.
- *Authorisation bypass*: a squad claim against the agent's squad; an agent header with a privileged name; a refresh token; another squad's run urn; `force` through an agent; a janitor credential in the configuration.
- *Resource exhaustion*: a 16 MB memory limit; a build beyond its timeout; 40 concurrent reads (503 beyond the backlog while readiness answers); 100 long-polls; an unwritable backup directory.
- *Agent-protocol abuse*: a wrong DTO type for each agent; a build task for another squad's product; a publish task with a foreign or finished `run_urn`, or a manifest missing a product; a certify call under the builder's name; a prune task while fenced.

## 11. Implementation plan

`tasks.md` has the checkboxes. `PY` is `.venv/bin/python`.

| # | Package | Owns | After | Verification |
|---|---|---|---|---|
| 1 | Rename | the 59 files naming the brand and the renamed units; `pyproject.toml`, `uv.lock` | | `make check` |
| 2 | Slice swap and contracts | the deletions and adaptations of `MAPS/upload-slice.md` sections 5.1, 5.2 and 5.5; `constants/`, `dtos/`, `configurations/`, `exceptions/app/warehouse/`; `application.py`, `production.py`; the `RELEASE_FETCH` slice answering 503; `mcp_server/`; the four `load_dotenv` sites; `pyproject.toml`, `.env.example`; `tests/conftest.py`, `tests/test_api_contract.py` | 1 | `make check` |
| 3 | Engine | `utilities/database/duckdb.py`, `migrations/warehouse/`, `tests/test_warehouse_{engine,catalog,database}.py` | 2 | `PY -m pytest -q tests/test_warehouse_{engine,catalog,database}.py` |
| 4 | Domain utilities | `utilities/warehouse/`, `constants/warehouse/{product,source}.py`, `tests/test_warehouse_utilities.py` | 2 | `PY -m pytest -q tests/test_warehouse_utilities.py` |
| 5 | Deployment tooling | `production.py`, `main.py`, `scripts/{verify_release,smoke_wheel}.py`, `deploy/`, `.github/`, `docs/{release,monitoring,mcp}.md`, `README.md:16,47`, `tests/test_{deployment,monitoring,release}.py` | 2 | `PY -m pytest -q tests/test_{deployment,monitoring,release}.py` |
| 6 | Repositories | `repositories/warehouse/`, `factories/{repository,utility}.py`, `tests/test_warehouse_repositories.py` | 3, 4 | `PY -m pytest -q tests/test_warehouse_repositories.py` |
| 7 | Agents | `agents/warehouse/`, `factories/agent.py`, `tests/warehouse_fixtures.py`, `tests/test_warehouse_{core,hardening}.py` | 6 | `PY -m pytest -q tests/test_warehouse_{core,hardening}.py` |
| 8 | Worker and lifecycle | `services/warehouse/`, `application.py`, `controllers/health/routes.py`, `utilities/metrics.py`, `scripts/{init,demo,verify_backup,smoke_wheel}.py`, `tests/warehouse_fixtures.py`, `tests/test_warehouse_{worker,lifecycle,operations}.py`, `tests/test_runtime.py` | 5, 7 | `PY -m pytest -q tests/test_warehouse_{worker,lifecycle,operations}.py tests/test_runtime.py` |
| 9 | HTTP operations | the seven services, orchestrators and controllers; `constants/api/definition/`; `factories/{service,orchestrator}.py`; `scripts/token.py`, `scripts/simulation/`; `tests/test_warehouse_{api,authorization}.py`, `tests/test_mcp*.py` | 8 | `make check` |
| 10 | Adversarial and crash | `tests/test_warehouse_{adversarial,crash}.py`; the CI step that repeats them | 9 | both files, 20 runs in a row |
| 11 | Closing | `legacy/` (deleted), `README.md`, `docs/warehouse.md`, `pyproject.toml` | 10 | `make check` and `openspec validate --all --strict` |

Packages 1 and 2 are strictly sequential. Then 3, 4 and 5 run in parallel, 5 also beside 6 and 7; 6 to 11 follow in order. Parallel packages share no file; a file named twice passes from the earlier owner to the later one.

Seams keep the tree green. Package 1 excludes `legacy/` from ruff, which fails lint on it today. Package 2 defines every constant, DTO, setting, counter name and exception of all seven operations but only the `RELEASE_FETCH` definition, so `APIS`, the routes and the journeys always agree. It creates `production.py` and declares in `pyproject.toml` that module, the `migrations.warehouse` package data and the scripts `warehouse-token`, `warehouse-init` and `warehouse-demo`; creates `tests/warehouse_fixtures.py` empty and loads it from `tests/conftest.py` as a plugin; re-homes the seven generic guards (`MAPS/upload-slice.md` section 5.5) onto `RELEASE_FETCH`; and gives the generic repository tests a model of their own. `controllers/api/v1/__init__.py` lets package 9 add routes without editing `application.py`. `duckdb==1.4.4` stays pinned; anything that needs the network happens in CI.

## 12. Risks, open questions and explicit non-goals

**Risks**

- *MotherDuck is untested.* The lease, the probe, conflict behaviour, `duckdb_tables()` and `COPY FROM DATABASE` there are UNVERIFIED. It stays behind `WAREHOUSE_ALLOW_MOTHERDUCK=1`. Acceptance is `tests/test_warehouse_engine.py` against `md:` with a real token, run by the owner.
- *DuckDB 1.4 lifecycle.* RUN notes that 1.4 left community support on 2026-11-17 and that MotherDuck will block 1.4 clients from March 2027. The engine version is part of the evidence, so an upgrade rebuilds everything.
- *Engine faults.* One statement can invalidate the instance (section 3.3). The UPDATE-shape test and exit 70 on internal errors contain it.
- *One process.* A restart interrupts the run in progress; a long build delays other runs.
- *Short pins.* Paging can end in 404 (section 6.5); the publication-rate alert shows when.
- *Offline rename.* Renaming the distribution changes `uv.lock`. Whether `uv lock --offline` succeeds here is UNVERIFIED; the fallback is a relock in CI.
- *Backup under concurrent writes* rests on one statement reading one snapshot. Package 8 tests a backup during a run.

**Open questions for the owner**: the MotherDuck database and its backup policy; who issues tokens with the `squads` claim in production (`warehouse-token` serves operators and tests); the production scale and memory limit.

**Review items rejected, with the reason**

- A run queue with fair dispatch: RUN requires 409 for an overlapping run, and section 5.3 handles starvation.
- A minimum retention time for replaced releases: it contradicts RUN's two-generation bound and its rejection of grace periods.
- `AgentAccessDTO.only`: a new field in a generic DTO. The generated matrix test and `blocked` give the same guarantee.
- A first release after readiness: RUN requires it before requests are accepted. The activation window is configurable instead.

**Non-goals**: converting prototype database files; migrating an existing Lattice PostgreSQL database; more than one coordinator process or uvicorn worker; caller-supplied SQL; products or sources beyond the four products, `FIXTURE` and `TPCH`; a login API (the identity provider stays external); upgrading DuckDB, including RUN's move to 1.4.5, which needs the network (`tasks.md` 11.5); the optional LLM explainer of failed runs (decision 7).

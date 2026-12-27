`PY` is `.venv/bin/python`. Commands run from the repository root. Section numbers refer to `design.md` of this change. Line numbers refer to the tree before package 1.

A package starts when the packages it depends on are merged. Packages 1 and 2 run strictly one after the other. Then 3, 4 and 5 run in parallel; 6, 7 and 8 follow in that order; 9 and 10 run in parallel; 11 closes. Packages that run in parallel share no file. A file named under two packages passes from the earlier one to the later one when the earlier one is merged. The last task of a package is its verification, and the package is done when that command passes.

Until task 2.6 is merged, do not run `main.py` or `python -m migrations` in a checkout that sits inside another project: their bare `load_dotenv()` reads a parent directory's `.env`.

## 1. Rename

**Owns**: the 59 tracked files that `git grep -Iil lattice -- . ':!legacy' ':!openspec'` lists (`pyproject.toml` and `uv.lock` among them) and the files under `deploy/` that it renames.

**Depends on**: nothing.

**Verify**: `make check`

- [ ] 1.1 In `pyproject.toml` name the distribution `verified-warehouse` and the scripts `warehouse-api`, `warehouse-simulate` and `warehouse-agent-key`, and add `extend-exclude = ["legacy"]` under `[tool.ruff]` (`ruff check legacy` reports 9 errors today). Regenerate `uv.lock` with `uv lock --offline`, or in CI when the local cache lacks a package. Delete the ignored directory `lattice_py.egg-info/`.
- [ ] 1.2 Replace the brand in code and tests (`lattice-py` becomes `verified-warehouse`, `lattice_py` becomes `verified_warehouse`, every other `lattice` becomes `warehouse` in the same letter case): the seven `LATTICE_` variables become `WAREHOUSE_` (`ENV`, `STAGE`, `INGRESS_URL`, `CONFIG_DIR`, `DOCUMENT_READ`, `TEST_DATABASE_URL`, `TEST_REDIS_URL`); headers `x-warehouse-stage` and `x-warehouse-release`; marker `warehouse-release.sha256`; JWT issuer `warehouse` and audience `warehouse-api` (`utilities/security/jwt.py:38-39`); Mongo database `warehouse` (`constants/mongo.py:18`); MCP server name `warehouse` (`constants/mcp.py:23`); history table `public.warehouse_migrations`; metric prefix `warehouse_`; wheel glob `verified_warehouse-*.whl`.
- [ ] 1.3 Rename `deploy/lattice*.service`, `deploy/lattice*.timer` and `deploy/monitoring/lattice*` to `warehouse*` with `git mv`. Inside them and in `deploy/build.sh`, `deploy/release.py` and `.github/workflows/` replace `/srv/lattice`, `/srv/lattice-mcp`, `/etc/lattice`, the state directory `lattice-metrics`, the users and groups, the job name and the alert names.
- [ ] 1.4 Replace the brand in `README.md`, `.env.example` and `docs/`.
- [ ] 1.5 Confirm that `git grep -Iil lattice -- . ':!legacy' ':!openspec'` prints nothing and that the diff holds nothing but the rename and the ruff exclusion.
- [ ] 1.6 Run `make check`. Lint and format pass, pytest reports 224 passed and 22 skipped, and the strict simulation reports no uncovered operation.

## 2. Slice swap and contracts

**Owns**: the 43 files deleted in 2.2 and every file adapted in 2.3 to 2.11; `constants/`, `dtos/`, `configurations/`, `exceptions/app/warehouse/`; `application.py`, `controllers/health/routes.py`, `utilities/metrics.py`, `middlewares/__init__.py`, `middlewares/request/__init__.py`; the `RELEASE_FETCH` slice (`controllers/api/v1/`, `orchestrator/api/v1/release_fetch.py`, `services/release_fetch.py`, `factories/`); `mcp_server/`; `scripts/simulation/`, `scripts/{verify_release,smoke_wheel,timer_metrics,prune_logs,provision_blacklist}.py`; `main.py` and `migrations/` for the changes named below; `pyproject.toml`, `.env.example`; `tests/conftest.py`, `tests/test_api_contract.py`, `tests/warehouse_fixtures.py` and the surviving tests of 2.12.

**Depends on**: 1.

**Verify**: `make check`

- [ ] 2.1 Move the survivors before deleting anything: `disposable_databases` from `tests/test_backup.py:58` to `tests/conftest.py`; the generic guards of `tests/test_upload.py` (`test_contract` :43, `test_identity` :73, `test_wrong_token_type` :85, `test_error_envelope` :118, `test_production_requires_settings` :135, `test_missing_journeys` :150, `test_no_live_configuration` :155) to `tests/test_api_contract.py`, aimed at `RELEASE_FETCH`; the S3 checksum test of `tests/test_storage_binding.py:41` to `tests/test_providers_aws.py`. Give `tests/test_database.py` and `tests/test_database_integration.py` a model and repository of their own in place of `Document` and `UploadRepository`.
- [ ] 2.2 Delete the 43 slice files (the 44th, `openspec/specs/document-upload/spec.md`, goes when this change is archived): `controllers/api/v1/{upload,metadata}.py`, `orchestrator/api/v1/upload.py`, `services/upload.py`, `repositories/{upload,local_upload}.py`, `models/document.py`, `middlewares/request/upload_concurrency.py`, `dtos/request/document/{__init__,abstraction,upload}.py`, `dtos/response/document/{__init__,abstraction,upload}.py`, `constants/api/definition/{document,metadata}.py`, `constants/api/description/document.py`, `utilities/storage/binding.py`, `utilities/document/{__init__,scanner,uploads,image}.py`, `migrations/{0001_document,0002_upload_attempt,0003_storage_integrity}.sql`, `scripts/{bind_storage,reconcile_uploads,backup}.py`, `scripts/simulation/journeys/upload.py`, `deploy/warehouse-reconcile.{service,timer}`, `deploy/warehouse-backup.{service,timer}`, `docs/backup.md`, `tests/test_{upload,upload_failures,upload_integration,storage_binding,reconcile_uploads,backup,release_integration}.py`, `tests/dtos/response/document/{__init__,abstraction}.py`. Keep the generic S3 utility, the `aws` and `images` extras and `--extra aws` in `deploy/build.sh`.
- [ ] 2.3 Rename `migrations/0004_middleware_logs.sql` to `0001_middleware_logs.sql` and update the names in `scripts/smoke_wheel.py:17-22`, `tests/test_database_integration.py:58` and `README.md:54`.
- [ ] 2.4 Add the warehouse constants and registry keys of sections 2.1 and 2.4: `constants/warehouse/{__init__,squad,status,limit}.py`; the eight `Agent` names in place of `DOCUMENT_READER`; the `Service`, `Orchestrator`, `Repository` and `Utility` keys; `UserType.ENGINEER` and `UserType.ANALYST`; for all seven operations the operation keys, summaries, messages, paths, sizes, descriptions and response maps; the tags and resources; `EXTERNAL_READ`, `BUILDER_READ` and `BUILDER_WRITE`; the two rate rules; 404 in `APIResponses.ERRORS`. Remove the DOCUMENT and UPLOAD entries and the imports they leave unused.
- [ ] 2.5 Add the DTOs and exceptions of section 2.1: `dtos/warehouse/`, `dtos/agent/warehouse/`, the request and response DTOs of the seven operations with the limits of section 6.5 and `extra="forbid"`, `exceptions/app/warehouse/`. Add the validator that makes `AgentConfigurationDTO` reject `RELEASE_COORDINATOR`, `CONTRACT_VERIFIER` and `JANITOR`, with a test.
- [ ] 2.6 Rewrite `Settings` as in section 7: remove the four slice fields and their five variables, rename `LOCAL_DOCUMENT_DIR` to `WAREHOUSE_LOCAL_DIR`, add the warehouse fields with their validation (an invalid scale fails before anything opens), stop requiring `DATABASE_URL` and the shared Redis in production, require an absolute database path or an allowed `md:` name and an explicit memory limit there. Update `.env.example`. Replace the bare `load_dotenv()` at `main.py:10`, `migrations/__main__.py:37`, `scripts/prune_logs.py:47` and `scripts/provision_blacklist.py:20` by `load_dotenv(Path.cwd() / ".env")`, with a test that a parent directory's `.env` is not read.
- [ ] 2.7 Remove the upload wiring from `application.py` (`:16,34,42,44,46,50,60,66-67,92-93,112-113,128-133,136,148-149,157,159-164,173`), add the parameter `open_warehouse: bool = True` and register `CONTROLLERS` in a loop. Remove the storage, scanner and record probes from `controllers/health/routes.py:24,27-30`, the upload exports from `middlewares/__init__.py:16,56` and `middlewares/request/__init__.py:4,10`, and replace the upload and scanner counters of `utilities/metrics.py:12-14,19-20` by the counter names of section 8.
- [ ] 2.8 Build the walking skeleton for `RELEASE_FETCH`: `constants/api/definition/release.py` as the only entry of `APIS`; `controllers/api/v1/__init__.py` exporting `CONTROLLERS`; `controllers/api/v1/release_fetch.py`, `orchestrator/api/v1/release_fetch.py` and `services/release_fetch.py`, which answers 503 `WAREHOUSE_UNAVAILABLE` until package 9; their entries in `factories/{service,orchestrator}.py`; the removal of the upload entries from `factories/{repository,model}.py`; `scripts/simulation/journeys/warehouse.py` covering the 401 and the 503.
- [ ] 2.9 Drop the metadata special case from `mcp_server/tools.py:8,10,21,66-67,77-78,83-90`, `mcp_server/__main__.py:8,35-37,41` and `mcp_server/server.py:20,43,53`. Adapt `tests/test_mcp.py` and `tests/test_mcp_definition.py` to the `ANALYST` agent and the `RELEASE_FETCH` tool.
- [ ] 2.10 Remove what the slice left in the deployment tooling: `storage_roundtrip`, the storage and scanner settings and the upload steps of `staging()` in `scripts/verify_release.py`; the `backup` and `reconcile` cases in `scripts/timer_metrics.py:11,36`, in `tests/test_monitoring.py:60` and in the timer alert of `deploy/monitoring/warehouse.rules.yml:130-132`, together; the four upload and scanner alerts (`:41-67`), their rule tests and their dashboard panels.
- [ ] 2.11 Declare in `pyproject.toml`: `production` in `py-modules`; the package data `"migrations.warehouse" = ["*.sql"]`; the scripts `warehouse-token = "scripts.token:main"`, `warehouse-init = "scripts.init:main"` and `warehouse-demo = "scripts.demo:main"`. Create `tests/warehouse_fixtures.py` with a docstring only and load it in `tests/conftest.py` with `pytest_plugins = ["tests.warehouse_fixtures"]`.
- [ ] 2.12 Adapt the surviving tests that used the slice as a vehicle: `tests/test_dependencies.py`, `tests/test_deployment.py`, `tests/test_logging_middleware.py`, `tests/test_monitoring.py`, `tests/test_prune_logs.py`, `tests/test_release.py`, `tests/test_runtime.py`. Delete only the cases that test scanning, upload concurrency or storage readback.
- [ ] 2.13 Confirm that `git grep -IlE "UploadService|UploadRepository|UploadConcurrencyMiddleware|UploadController|UploadOrchestrator|DOCUMENT_UPLOAD|DOCUMENT_METADATA|DOCUMENT_READER|reconcile_uploads|bind_storage|document_read|scanner_socket" -- . ':!legacy' ':!openspec'` prints nothing (57 files today).
- [ ] 2.14 Run `make check`. The strict simulation covers `RELEASE_FETCH` and reports no uncovered operation.

## 3. Engine

**Owns**: `utilities/database/duckdb.py`, `migrations/warehouse/`, `tests/test_warehouse_engine.py`, `tests/test_warehouse_catalog.py`, `tests/test_warehouse_database.py`.

**Depends on**: 2.

**Verify**: `.venv/bin/python -m pytest -q tests/test_warehouse_engine.py tests/test_warehouse_catalog.py tests/test_warehouse_database.py`

- [ ] 3.1 Write `tests/test_warehouse_engine.py`, parametrised by target (a file under `tmp_path`; also `md:<name>` when `WAREHOUSE_TEST_MOTHERDUCK` is set). It pins the engine behaviours the design relies on: (a) an in-place `UPDATE` of the keyed pointer row commits beside an open reader, and `UPDATE ... RETURNING` on it fails at commit; (b) `SET x = x` writes nothing and conflicts with nobody, while `token = token + 1` makes an overlapping writer fail with `TransactionException`; (c) a compare-and-swap on a fresh snapshot with a stale base affects 0 rows; (d) after a duplicate-key COMMIT failure the connection cannot roll back; (e) a CHECK passes when it evaluates to NULL; (f) a transaction opened before a `DROP TABLE` still reads the table, and `CHECKPOINT` is refused while it is open; (g) a table created in an uncommitted transaction is not listed by `duckdb_tables()` on another cursor; (h) a half-fetched cursor stalls a checkpointing commit and `fetchall()` does not; (i) `interrupt()` ends a running statement and does nothing between statements; (j) `fetchall()` after an `UPDATE` returns `[(affected,)]`; (k) a second process cannot open a file the owner holds, read-only included; (l) the owner's own open and close of the database file releases DuckDB's lock, and the sidecar lock still refuses the second process; (m) a schema named like the catalog is ambiguous; (n) `ATTACH`, `COPY FROM DATABASE` and `DETACH` copy the database with a reader open and under the lock-down settings; (o) the lock-down settings refuse a later `SET` and a read outside the allowed directories.
- [ ] 3.2 Write `utilities/database/duckdb.py` as in sections 1.3 and 4.0: `DuckDBDatabaseUtility` (sidecar lock, one `duckdb.connect()`, the four lanes, `transaction`, `read`, `_commit`, `after_commit`, cancellation by flag and `interrupt()`, timeouts, `os._exit(70)` on a COMMIT that raises and on `InternalException` or `FatalException`, sizes from `PRAGMA database_size`, `os.stat` and `os.statvfs`), `DuckDBSession` (`rows`, `one`, `affected`, `execute`, all through `fetchall()`) and `DatabaseBusyError`. It imports nothing from the warehouse packages.
- [ ] 3.3 Write `tests/test_warehouse_database.py`: a transaction commits or rolls back as one unit; `after_commit` runs on the pool thread only after COMMIT; a cancelled or timed-out caller waits for its thread and the transaction is rolled back; a caller cancelled during COMMIT does not interrupt it; the READ lane refuses the 36th concurrent read with `DatabaseBusyError` while the reserved thread still answers; a second process exits because of the sidecar lock; a child whose `_commit` raises exits with status 70 and logs CRITICAL on logger `warehouse`; closing releases both locks.
- [ ] 3.4 Write `migrations/warehouse/0001_catalog.sql` with the schema of section 3.2 and the header `-- compatible-with: 1`, and the runner `migrations/warehouse/__init__.py` as in section 3.5.
- [ ] 3.5 Write `tests/test_warehouse_catalog.py`: the script runs on a file named `warehouse.duckdb`; every CHECK refuses its violation and its NULL variant; each UPDATE statement of sections 4.3, 4.5, 5.4 and 5.6 runs on the packaged schema without an engine error; the identity literals equal the `Agent` values; the runner applies to an empty database, writes nothing when the history is equal, refuses a changed checksum, refuses a catalog whose `compatible_with` is above the code, and refuses a prototype file.
- [ ] 3.6 Run `.venv/bin/python -m pytest -q tests/test_warehouse_engine.py tests/test_warehouse_catalog.py tests/test_warehouse_database.py`.

## 4. Domain utilities

**Owns**: `utilities/warehouse/`, `constants/warehouse/product.py`, `constants/warehouse/source.py`, `tests/test_warehouse_utilities.py`.

**Depends on**: 2.

**Verify**: `.venv/bin/python -m pytest -q tests/test_warehouse_utilities.py`

- [ ] 4.1 Write `constants/warehouse/product.py`: `PRODUCTS: dict[str, ProductDTO]` with the SQL and reference SQL moved verbatim from `legacy/products.py:16-106` and each product's squad (section 5.1). The registry is mutable and read at call time. Import it by module path; `constants/warehouse/__init__.py` is not edited.
- [ ] 4.2 Write `constants/warehouse/source.py`: `FIXTURE_SOURCE`, pure SQL that creates small deterministic versions of the TPC-H tables the products read, and the statements that generate the `TPCH` source, which alone install and load the extension.
- [ ] 4.3 Write `DigestUtility`: canonical JSON and the SHA-256 contract digest over `{dependencies, grain, sql, reference}`. Test that a change to each of the four parts changes the digest and that the squad does not.
- [ ] 4.4 Write `PlanUtility.levels`: dependency levels of the declared products; a cycle or an unknown dependency raises `PlanError` with the detail "Cycle or unknown dependency". Test both and the order of the four products.
- [ ] 4.5 Write `EntitlementUtility.authorise(principal, products, force)` with the rules of sections 5.8 and 9.2. Test every row and column of the matrix, the empty product list and a squad claim that disagrees with the agent's squad.
- [ ] 4.6 Write `WarehouseGateUtility` (state, epoch, boot id, the pin lock, `PinRegistry`, `ReleaseIndex`) and `BuildEventsUtility` (the `START` and `VERIFIED` lines in the prototype's format, sink defaulting to `logging.getLogger("warehouse").info`). Test pin registration and release, candidate pins by run, index shrinking and a sink that raises.
- [ ] 4.7 Run `.venv/bin/python -m pytest -q tests/test_warehouse_utilities.py`.

## 5. Deployment tooling

**Owns**: `production.py`, `main.py`, `scripts/verify_release.py`, `scripts/smoke_wheel.py`, `deploy/`, `.github/`, `docs/release.md`, `docs/monitoring.md`, `docs/mcp.md`, `tests/test_deployment.py`, `tests/test_monitoring.py`, `tests/test_release.py`.

**Depends on**: 2.

**Verify**: `.venv/bin/python -m pytest -q tests/test_deployment.py tests/test_monitoring.py tests/test_release.py`

- [ ] 5.1 Create `production.py` with `production_settings` and `production_app`, moved from `scripts/verify_release.py:30-56`, and import them from there in `main.py` and `scripts/verify_release.py`.
- [ ] 5.2 Rewrite `main.run()` as in section 8: map `SIGTERM` to `signal.default_int_handler`, build `uvicorn.Config(app, workers=1, proxy_headers=False, access_log=False, timeout_graceful_shutdown=45)`, run `uvicorn.Server`, catch `KeyboardInterrupt`, replace uvicorn's `SystemExit(3)` by `app.state.exit_status` when the server never started, and warn when `WEB_CONCURRENCY` is set. Test with a stub application in a child process: status 0 after `SIGTERM`, statuses 75 and 78 after a startup refusal, one process with `WEB_CONCURRENCY=4`.
- [ ] 5.3 Write `deploy/warehouse.service` as in section 8 (`ExecStart=/srv/warehouse/current/bin/python -I -m main`, `StateDirectory=warehouse`, `RestartPreventExitStatus=78`, a start limit of 5 in 300 s, the existing hardening lines) and replace `deploy/warehouse-mcp.service` by the template `deploy/warehouse-mcp@.service` (`/etc/warehouse/mcp-%i.env`, `/srv/warehouse-mcp/%i/current`). Test the unit texts.
- [ ] 5.4 Adapt `deploy/release.py` and `scripts/verify_release.py`: PostgreSQL migrations only when `DATABASE_URL` is set; `--activation-seconds` in place of the fixed 60 s (`scripts/verify_release.py:146`); before a rollback run `python -I -m scripts.init --check` with the previous build and stop when it fails; `--agent` for the MCP actions; preflight builds the application with `open_warehouse=False`; smoke reads the active release and starts one unforced run.
- [ ] 5.5 Rewrite the monitoring files: the generic alerts under their new names; the alerts `WarehouseNoActiveRelease`, `WarehouseRunFailing`, `WarehouseRunStuck`, `WarehousePublicationRateHigh`, `WarehousePruneOverdue`, `WarehouseBackupOverdue`, `WarehouseIntegrityFailed`, `WarehouseDiskLow` and `WarehouseRestartLoop` with rule tests; dashboard panels for the gauges of section 8.
- [ ] 5.6 Adapt `.github/workflows/checks.yml`: remove the `pg_dump` step (`:94-102`), install the TPC-H extension and set `WAREHOUSE_TEST_REQUIRE_TPCH=1`. Make `scripts/smoke_wheel.py` check that the wheel holds `migrations/warehouse/0001_catalog.sql` and the module `production`.
- [ ] 5.7 Rewrite `docs/release.md`, `docs/monitoring.md` and `docs/mcp.md` for the warehouse: one coordinator, the state directory, the bootstrap with `warehouse-init`, the activation window, the alerts, one MCP worker per agent.
- [ ] 5.8 Run `.venv/bin/python -m pytest -q tests/test_deployment.py tests/test_monitoring.py tests/test_release.py`. In CI also `promtool test rules`, the wheel build and `scripts/smoke_wheel.py`, which cannot run here.

## 6. Repositories

**Owns**: `repositories/warehouse/`, `factories/repository.py`, `factories/utility.py`, `tests/test_warehouse_repositories.py`.

**Depends on**: 3, 4.

**Verify**: `.venv/bin/python -m pytest -q tests/test_warehouse_repositories.py`

- [ ] 6.1 Write `IWarehouseRepository(ILayer, ABC)` after `repositories/document.py:8-18` and `SourceRepository` (the snapshot row; the `FIXTURE` and `TPCH` sources; a second generation on one database is refused).
- [ ] 6.2 Write `ArtifactRepository` (`CREATE TABLE artifact_<uuid4 hex> AS`, the artifact row with the calling builder's name and squad) and `EvidenceRepository` (the schema, grain and reconciliation checks and the guarded evidence insert of section 4.2, which takes the builder from the artifact row).
- [ ] 6.3 Write `ReleaseRepository` (the compare-and-swap, the proof statement, the release insert and the guarded finish of section 4.3; the lease statements of section 5.6) and `RunRepository` (admission insert, idempotency lookup, guarded status writes, the settle step, journal reads with the squad filter, journal trimming).
- [ ] 6.4 Write `PruneRepository` (the fence, the table list, the drops and the retirements of section 4.5) and `ReaderRepository` (the pinned read of section 4.4 with `ORDER BY ALL LIMIT ? OFFSET ?`).
- [ ] 6.5 Register the seven repositories in `factories/repository.py` and the six utilities in `factories/utility.py`.
- [ ] 6.6 Write `tests/test_warehouse_repositories.py`: each statement on a fixture database; a stale base gives `StaleReleaseError` and a moved epoch gives `FencedError`; each proof flag gives its message fragment; a status write on a finished run reports no row; and each repository called as the wrong actor is refused (evidence for an artifact the verifier built, a builder of another squad, a privileged name as builder, a mover other than `RELEASE_COORDINATOR`, a requested product of another squad).
- [ ] 6.7 Run `.venv/bin/python -m pytest -q tests/test_warehouse_repositories.py`.

## 7. Agents

**Owns**: `agents/warehouse/`, `factories/agent.py`, `tests/warehouse_fixtures.py`, `tests/test_warehouse_core.py`, `tests/test_warehouse_hardening.py`.

**Depends on**: 6.

**Verify**: `.venv/bin/python -m pytest -q tests/test_warehouse_core.py tests/test_warehouse_hardening.py`

- [ ] 7.1 Write `IWarehouseAgent`, `BuilderAgent` with its four squad subclasses, and `VerifierAgent` (`certify` inside the builder's transaction; `run(AuditTaskDTO)` for the integrity check of section 8). Every agent rejects a task DTO that is not its own.
- [ ] 7.2 Write `CoordinatorAgent`: plan (section 4.1), candidate, publish, and the whole run with prune first and one retry on a stale base. Write `JanitorAgent`: prune (section 4.5) and backup (section 8), the verification child passed in as a callable. Write `AnalystAgent`: pinned reads (section 4.4).
- [ ] 7.3 Write `Crew` and `compose_crew(settings)` in `agents/warehouse/crew.py`: the one place that builds the database utility, the gate, the repositories and the agents, with `open()` (sidecar lock, connect, engine settings, lock-down, catalog, index, first release, lease on `md:`) and `close()`. Register the eight agents in `factories/agent.py`.
- [ ] 7.4 Fill `tests/warehouse_fixtures.py` with `crew` (a `FIXTURE` warehouse under `tmp_path`) and `tpch_crew` (a copy of a session-scoped TPC-H 0.01 template with a published base release and a helper that admits a journal row for a stepwise candidate; skipped without the extension unless `WAREHOUSE_TEST_REQUIRE_TPCH=1`).
- [ ] 7.5 Write `tests/test_warehouse_core.py` with the 19 prototype tests under their names, driven as the table of section 4.6 says: `test_stale_dependency_race_recovers_and_reader_stays_pinned`, `test_independent_squads_have_concurrent_transactions`, `test_failed_contract_keeps_previous_release`, `test_interrupted_build_recovers_after_reopen`, `test_process_exit_before_publish_keeps_previous_release`, `test_unverified_artifact_cannot_publish`, `test_invalid_scale_never_opens_database`, `test_competing_publishers_have_one_winner`, `test_failure_after_pointer_update_rolls_back_release`, `test_contract_upgrade_rebuilds_impacted_products`, `test_reader_samples_pinned_schema_after_contract_change`, `test_contract_rejects_independent_schema_and_grain_faults`, `test_missing_verified_table_cannot_publish`, `test_missing_base_table_rebuilds_its_descendants`, `test_invalid_dependency_graph_does_not_stage_artifacts`, `test_process_exit_on_both_sides_of_publication_commit`, `test_concurrent_reader_sessions_remain_consistent`, `test_duckdb_memory_exhaustion_leaves_release_readable`, `test_all_months_match_an_independent_python_oracle`.
- [ ] 7.6 Write `tests/test_warehouse_hardening.py` with the tests of the pending proposal: `test_second_process_cannot_open_an_owned_database`, `test_prune_keeps_what_a_release_reader_or_candidate_holds`, `test_prune_during_a_build_keeps_its_staged_artifacts`, `test_storage_stops_growing_under_refresh_and_prune` (six cycles of restart, run, prune), `test_refreshes_keep_at_most_the_release_they_replace`, `test_declared_products_can_change_between_releases` (a product added and a product removed), `test_existing_warehouse_starts_without_the_tpch_extension`, `test_failed_commit_ends_the_process` (status 70 in a child), and one log line on logger `warehouse` from each publication and each prune.
- [ ] 7.7 Add the separation-of-duties tests to the same file: `compose_crew` gives each agent only the repositories of section 5.1; an artifact whose definition changed in any of the four parts is rebuilt; a build that starts from a superseded base is refused at publication; no module under `agents/`, `repositories/warehouse/` or `utilities/warehouse/` imports `utilities.llm` or `services.llm`.
- [ ] 7.8 Run `.venv/bin/python -m pytest -q tests/test_warehouse_core.py tests/test_warehouse_hardening.py`.

## 8. Worker and lifecycle

**Owns**: `services/warehouse/`, `application.py`, `controllers/health/routes.py`, `utilities/metrics.py`, `scripts/init.py`, `scripts/demo.py`, `scripts/verify_backup.py`, `tests/warehouse_fixtures.py`, `tests/test_warehouse_worker.py`, `tests/test_warehouse_lifecycle.py`, `tests/test_warehouse_operations.py`, `tests/test_runtime.py`.

**Depends on**: 5, 7.

**Verify**: `.venv/bin/python -m pytest -q tests/test_warehouse_worker.py tests/test_warehouse_lifecycle.py tests/test_warehouse_operations.py tests/test_runtime.py`

- [ ] 8.1 Write `ReleaseWorker` in `services/warehouse/worker.py` as in sections 5.3 to 5.5: shielded admission in one CONTROL transaction (settle, idempotency, slot check, insert, hold, enqueue in `after_commit`), one release slot and one maintenance slot, dispatch under the run timeout, the mapping from exceptions to failure codes, guarded failure writes, the long-poll condition with 64 waiters, and a stop that cancels the run in progress and writes `FAILED`, `SHUTDOWN`.
- [ ] 8.2 Write `MaintenanceScheduler` in `services/warehouse/scheduler.py` (a 30 s tick, the three intervals, nothing due at start, backup never on `md:`) and the `app.state` getters in `services/warehouse/state.py`.
- [ ] 8.3 Open the warehouse in the lifespan of `application.py` as in section 1.4: `compose_crew`, `crew.open()`, worker and scheduler after `logs.initialize()` (`:121`), closed first; `app.state.crew`, `app.state.release_worker` and `app.state.exit_status`; the `UtilityDependency(Utility.DUCKDB_DATABASE)` override. `create_app` opens nothing in its body, and with `open_warehouse=False` the lifespan opens nothing either.
- [ ] 8.4 Add the warehouse probe to `/ready` (gate `ACTIVE`, an active release, `SELECT 1` on the reserved READ thread, inside the 3 s budget) and the gauges of section 8 to `utilities/metrics.py`.
- [ ] 8.5 Write `scripts/init.py` (`warehouse-init`: source snapshot and first release with the service stopped; `--check` opens the catalog read-only and reports whether this build can run on it), `scripts/demo.py` (`warehouse-demo`: a fresh database, a first release, a stale rejection and its recovery, the release it serves, then prune and close) and `scripts/verify_backup.py`.
- [ ] 8.6 Add `warehouse_app` and the tokens per user type and squad to `tests/warehouse_fixtures.py`.
- [ ] 8.7 Write `tests/test_warehouse_worker.py`: a run is admitted and published; the same `request_urn` returns the same run and a different body gives 409; a second run is refused before anything is built; a request cancelled during admission leaves no row or a row that executes; a run of another boot is reported `INTERRUPTED` and settled by the next admission; build and run timeouts give their codes; a stale base is retried once; a stop writes `SHUTDOWN`.
- [ ] 8.8 Write `tests/test_warehouse_lifecycle.py`: a start with a release present leaves the database file byte-identical with the same mtime and no WAL; a start without a release publishes one before the lifespan yields; production without a source snapshot exits 78 and names `warehouse-init`; a held lock exits 75; a prototype file and an incompatible catalog exit 78; `SIGTERM` exits 0 while idle and during a run; `create_app` creates no file; with `open_warehouse=False` the warehouse operation answers 503 and every other route works. Adapt `tests/test_runtime.py` to the new lifespan.
- [ ] 8.9 Write `tests/test_warehouse_operations.py`: a backup taken during a run opens in a child process and passes the integrity queries; retention keeps `WAREHOUSE_BACKUP_KEEP` copies; a backup on `md:` fails with `BACKUP_FAILED`; the integrity run finds a dropped table and a table without a catalog row; the scheduler admits due runs; `/ready` fails without an active release and while fenced; the counters and gauges appear in `/metrics`; `test_demo_runs_from_a_fresh_database`.
- [ ] 8.10 Run `.venv/bin/python -m pytest -q tests/test_warehouse_worker.py tests/test_warehouse_lifecycle.py tests/test_warehouse_operations.py tests/test_runtime.py`.

## 9. HTTP operations

**Owns**: `services/{product_list,product_fetch,release_fetch,run_create,run_fetch,run_list,maintenance_create}.py`, `orchestrator/api/v1/`, `controllers/api/v1/`, `constants/api/definition/`, `factories/service.py`, `factories/orchestrator.py`, `scripts/token.py`, `scripts/simulation/`, `tests/test_warehouse_api.py`, `tests/test_warehouse_authorization.py`, `tests/test_mcp.py`, `tests/test_mcp_definition.py`.

**Depends on**: 8.

**Verify**: `make check`

- [ ] 9.1 Add the definitions of the six remaining operations in `constants/api/definition/{product,run,maintenance}.py` as the table of section 6.1 says, and mix them into `APIDefinition` and `APIS`.
- [ ] 9.2 Write one request service, one orchestrator and one controller per operation as in section 6.3, complete `services/release_fetch.py`, extend `CONTROLLERS` and register the keys in `factories/{service,orchestrator}.py`. Services build the `PrincipalDTO` from the request context, call `EntitlementUtility`, and reach the crew and the worker through `services/warehouse/state.py`.
- [ ] 9.3 Write `scripts/token.py` (`warehouse-token`): it prints an access token for a subject, a user type and a list of squads, signed with the configured key, and never logs it.
- [ ] 9.4 Write the journeys of section 10: `WarehouseJourney` and `AgentJourney`, with an engineer token of another squad and the agent headers in the simulation context. The strict simulation covers all seven operations.
- [ ] 9.5 Write `tests/test_warehouse_api.py`: every operation with its success status and each error status of section 6.1; pagination and window limits; a retired release answers 404; `wait_seconds` returns when the run ends; a 65th waiter is answered at once; run visibility by squad; `detail` for administrators only; envelopes and fixed messages.
- [ ] 9.6 Write `tests/test_warehouse_authorization.py`: the matrix of section 9.2 generated from `APIS`, the user types and `Agent`, failing on any pair the matrix does not decide; `force` and the empty list for administrators only; a builder agent limited to its squad. Extend the MCP tests: the tools each agent gets, and a configuration naming an in-process agent is rejected.
- [ ] 9.7 Run `make check`. The strict simulation reports seven covered operations and none uncovered.

## 10. Adversarial and crash

**Owns**: `tests/test_warehouse_adversarial.py`, `tests/test_warehouse_crash.py`, and the step of `.github/workflows/checks.yml` that repeats them.

**Depends on**: 8.

**Verify**: `for i in $(seq 20); do .venv/bin/python -m pytest -q tests/test_warehouse_adversarial.py tests/test_warehouse_crash.py || exit 1; done`

- [ ] 10.1 Races: publish against prune against 8 readers for 150 rounds, then the integrity audit; prune during a build; two admissions at once with one 409; a request cancelled during admission; a read pinned while its release is pruned.
- [ ] 10.2 Crash points in `tests/test_warehouse_crash.py`: a child killed with `os._exit` after the admission commit, after a staging commit, before and after the publish COMMIT, inside prune and before the backup rename; `kill -9` during a run; a COMMIT that raises. After each reopening there is one complete release, a consistent journal and a bounded set of tables.
- [ ] 10.3 Hostile input: product and release names with quotes, semicolons, `../`, NUL and 10 kB of text; negative and huge windows; 33 products; extra fields; a 5 KiB body without a token. None reaches SQL text and each gets its fixed error.
- [ ] 10.4 Authorisation bypass: a squad claim against the agent's squad; an agent header with a privileged name; a refresh token; another squad's run urn; `force` through an agent; a janitor credential in the configuration.
- [ ] 10.5 Resource exhaustion: a 2 MB memory limit; a build beyond its timeout; 40 concurrent reads, with 503 beyond the backlog while `/ready` answers; 100 long-polls; an unwritable backup directory. The active release stays readable in each case.
- [ ] 10.6 Agent-protocol abuse: a wrong DTO type for each agent; a build task for another squad's product; a publish task with a foreign or finished `run_urn` or a manifest missing a product; a certify call under the builder's name; a prune task while fenced.
- [ ] 10.7 Add the CI step that runs the two files 20 times.
- [ ] 10.8 Run `for i in $(seq 20); do .venv/bin/python -m pytest -q tests/test_warehouse_adversarial.py tests/test_warehouse_crash.py || exit 1; done`.

## 11. Closing

**Owns**: `legacy/`, `README.md`, `docs/warehouse.md`, `pyproject.toml`.

**Depends on**: 9, 10.

**Verify**: `make check && OPENSPEC_TELEMETRY=0 DO_NOT_TRACK=1 openspec validate --all --strict`

- [ ] 11.1 Confirm that each of the 19 names of task 7.5 is a passing test in `tests/test_warehouse_core.py` and that each hardening test of task 7.6 passes, then delete `legacy/` and remove `extend-exclude = ["legacy"]` from `pyproject.toml`.
- [ ] 11.2 Rewrite `README.md` for the warehouse: what it is, `make install`, `warehouse-demo`, the seven operations, the user types and squads, one coordinator and one worker, the production requirements of section 7.
- [ ] 11.3 Write the runbooks of section 8 in `docs/warehouse.md`: bootstrap with `warehouse-init`; a failed run by error code; exit 70; exit 75 and a held lock; exit 78; restore from a backup; access-log backups with the PostgreSQL provider's tools; disk full; catalog rollback; MotherDuck takeover.
- [ ] 11.4 Run `make check && OPENSPEC_TELEMETRY=0 DO_NOT_TRACK=1 openspec validate --all --strict`.
- [ ] 11.5 Owner, with network access and a MotherDuck token: run `tests/test_warehouse_engine.py` with `WAREHOUSE_TEST_MOTHERDUCK=md:<name>`. Keep `WAREHOUSE_ALLOW_MOTHERDUCK` unset in production until it passes.

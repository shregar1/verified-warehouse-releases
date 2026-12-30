## Why

The coordinator is correct for one demo run but not for months of operation, and since 2026-12-27 it also sits behind an HTTP server. Its storage grows without bound for two reasons: superseded and failed artifact versions are never removed (about 2.5 MB per refresh at SF0.01, about 45 MB at SF1), and DuckDB 1.4.4 never compacts the two append-only catalog tables, because they have primary keys. Thirty seconds of reads and refreshes through the server took a 10 MB database to 150 MB. The server builds every overlapping refresh in full before all but one lose the publication race, and anyone who can reach it can read data and start rebuilds.

Verification can also be bypassed without anyone noticing. Evidence is keyed on a version number that a person has to raise by hand, so an edited product query is published as verified with the old rows. And the tests cannot see several guarantees break: a reader that ignores its pinned release, and a candidate bound to the wrong base release, both pass all 21 tests.

A full disk can make it serve wrong data. When a commit fails and the process carries on, DuckDB can keep answering from state that was never stored. In 9 of 160 trials on DuckDB 1.4.4 and 1.4.5, the running coordinator then read zero rows from a table of the active release, and a normal shutdown wrote that damage into the file. The server makes this likely to matter, because it runs for weeks and reads while it commits.

The coordinator also reopens the database for every operation, reports a failed commit as "cannot rollback - no transaction is active", cannot publish after a product is removed, and cannot open an existing database on a host that has neither the TPC-H extension nor the network.

## What Changes

- Move DuckDB from 1.4.4 to 1.4.5, the last release of its line, which compacts tables with primary keys. The catalog stays as it is, and an existing database stops growing without being converted.
- **BREAKING** Hold one DuckDB instance from start until a new `Warehouse.close()`. Another process can no longer open the database file between operations: it fails at once with DuckDB's lock error. The per-operation open and close, and the lock that guarded it, are removed. An absent path, `None` or empty, is refused. The first became a database named `None`, and the second would now be one that exists only in memory.
- **BREAKING** End the process when a transaction cannot finish. Whatever stops its last `COMMIT` or `ROLLBACK`, an interrupt included, is logged, and the process exits with status 70 without closing the database. The next start recovers a complete verified release from disk.
- Add `Warehouse.prune()`. It drops every artifact version and verification record that neither the active release nor a live reader session holds, and every release record but the active one. It belongs between builds: a build that it overtakes fails or is refused publication, so nothing incomplete publishes.
- Build each manifest from the currently declared products, so removing a product no longer blocks publication.
- **BREAKING** Key verification evidence on a digest of the product's definition (dependencies, grain, query, reference query) instead of the hand-kept `Product.contract` number, which becomes a read-only property. An edited definition is rebuilt and verified again without anyone remembering to. Every product is rebuilt once after the upgrade.
- Install and load the TPC-H extension only when generating data, so an existing database restarts without the network.
- **BREAKING** Send build, publication, and prune events to the standard `logging` module (logger `warehouse`) instead of `print`. The demo configures logging, prunes after recovery, and closes the warehouse.
- In the HTTP server:
  - Prune before every build: the first one at start and each refresh. Change nothing at start when a release exists, so a restart can serve it from a full disk. Run one refresh at a time and answer an overlapping one with 409 before it builds anything.
  - When `WAREHOUSE_TOKEN` is set, require it as a bearer token on every path but the health check. Answer a request without it before reading its body, and close that connection, the health check's included. Refuse to listen beyond the local machine without a token, and log a warning when running without one.
  - Answer 404 instead of 500 for a declared product that the active release does not hold yet, and 422 for a refresh with a misspelled key, which used to answer 200 and rebuild nothing.
  - Stop on a termination signal as on Ctrl-C: finish requests in progress and exit 0. A further signal cannot cut the closing of the database short. Before the server accepts requests, a termination signal ends it at once, and the next start builds again.
  - Show warehouse events in the server log, and run one worker whatever `WEB_CONCURRENCY` says.
- Tighten eight existing tests that passed with a guarantee removed, and run the demo and the server as programs inside the suite.
- Run the test suite in CI on the oldest and newest supported Python. Cap Python below 3.15, and ignore every DuckDB side file.
- Bring the README and design note in line with the new behavior, and add the source the design note is generated from.

## Capabilities

### New Capabilities

- `release-api`: reads and refreshes served over HTTP by the coordinator process. Covers pinned reads, refresh, one refresh at a time, bounded storage under refresh, access control, and the server's lifecycle. The server exists but has no spec yet.

### Modified Capabilities

- `verified-releases`: adds requirements for bounded storage, exclusive database ownership, declared product changes, restart without the generator, operational events, and transactions that cannot finish. "Verified atomic releases" now follows the product's definition instead of a contract number. "Stale publication recovery" gains the case of a build that starts from a superseded base. The demo requirement gains pruning and an absent path.

## Impact

- `warehouse.py`: connection lifecycle, `transaction()`, `build()`, new `prune()` and `close()`, logging. `Warehouse.connection_lock` is removed. The catalog tables do not change.
- `products.py`: `Product.contract` becomes a derived property. Nothing in the repository passes `contract=` except two tests, which change.
- `demo.py`: logging setup replaces the hand-rolled output lock; prune and close are added.
- `server.py`: prune and a refresh guard in `/refresh`, the token check as middleware, the 404, the stricter request body, and in `main()` logging setup, the handling of both stop signals, and the prune before the first build.
- `test_warehouse.py`: sixteen new tests, and eleven existing ones change: eight are tightened, and three only follow the new API. The hook that silenced the old `print` default is gone from all of them. `test_server.py`: eight new tests, both existing ones extended, and each test gets its own warehouse. The suite goes from 21 tests to 45.
- `.github/workflows/test.yml` and `design_note.py` are new. `README.md`, `design-note.pdf`, `pyproject.toml`, `uv.lock`, and `.gitignore` are updated.
- One new setting, the `WAREHOUSE_TOKEN` environment variable. No new dependency: `fastapi`, `uvicorn`, and `httpx2` came with the server. `reportlab` is needed only to regenerate the design note and is not installed with the project.
- Whoever runs the coordinator for long has to restart it after an abnormal exit, as any process supervisor does. On a disk that stays full it serves the last release, and a refresh usually ends it again.
- A database file created by the current code still opens and works. Its products are rebuilt once and it stops growing. The space it has already lost stays lost.
- This change builds on the commit that adds the HTTP server (`server.py`, `test_server.py`, and its edits to `README.md`, `pyproject.toml`, `uv.lock`, and `.gitignore`).
- It targets the files at the repository root. A local branch, `scaffold-migration`, moves the same files to `legacy/` and keeps them as the reference for a port. The port's own change there adds requirements with the same names as this one, so it has to modify them instead once this change is archived and merged.
- Only local database files are covered. The server also accepts a MotherDuck database (`--db md:...`); nothing here was measured there, and design.md lists what would have to be.
- DuckDB stays on the 1.4 line, which left community support on 2026-11-17. Moving to 2.0 is a separate change: one test fails there, because a product's column type changes.

# Verified warehouse releases

Two squads build Sales and Fulfillment products concurrently over a shared
TPC-H model. Readers pin a verified release, and a publication race demonstrates
why a candidate can pass its contract and still be stale.

## Run the demo

From the project directory, with [uv](https://docs.astral.sh/uv/) and Python 3.11
or newer available:

```sh
uv run --locked python demo.py
```

The first run installs pinned DuckDB and its matching TPC-H extension, generates
SF1 locally, and publishes all four products. It stages a Sales candidate,
publishes a competing shared-model refresh, rejects the stale candidate, and
rebuilds Sales and Reporting on the new release. Look for `REJECTED` and
`RECOVERED` and compare the release IDs on the `BASE`, `UPSTREAM RELEASE`, and
`PINNED` lines. Sales and Fulfillment print monotonic timestamps so their
execution overlap is visible.

The database defaults to `.demo/warehouse.duckdb`. Rerunning uses the existing
source snapshot and stages new artifact versions. Use `--db PATH` for a separate
database and `--scale 0.01` for a quicker run. Use a new path when changing
scale. Allow several GB of disk space at SF1 since historical versions are kept.
Run a single demo process per database. Initial dependency and extension
installation can require network access.

## Run the server

```sh
uv run --locked python server.py
```

This starts the coordinator as an HTTP server on `127.0.0.1:8000`, so other
programs query the warehouse without opening the DuckDB file. It takes the same
`--db` and `--scale` options as the demo, plus `--host` and `--port`, and
publishes a first release if the database has none. Interactive docs are at
`/docs`.

| Request | Result |
| --- | --- |
| `GET /health` | Source snapshot and active release ID |
| `GET /release` | Active release and its artifact per product |
| `GET /products` | Declared products with owner, dependencies, and grain |
| `GET /products/{name}` | Row count and three sample rows from one pinned release |
| `POST /refresh` with `{"products": [...]}` | Rebuilds those products and their consumers, then publishes |

A refresh that loses a publication race returns 409 and can be retried. Decimal
values are returned as strings. The server has no authentication and `/refresh`
changes the warehouse, so keep it on a trusted network. Run one server per
database and do not run the demo against the same file while it is up.

## Run the tests

```sh
uv run --locked python -m unittest -v
```

Tests generate SF0.01 in isolated temporary databases. They cover competing
publishers and concurrent readers, stale or missing artifacts, contract upgrades,
schema and grain faults, and an independent Python check of the monthly totals.
They also exercise DuckDB memory exhaustion and abrupt process exit on both sides
of the publication commit.

[Design note](design-note.pdf) · [OpenSpec requirements](openspec/specs/verified-releases/spec.md)

The supported consumer interface is `Warehouse.reader()`. Each call opens a
session that pins a release and exposes product counts and sample rows. The
demo assumes trusted SQL and exclusive warehouse file ownership.

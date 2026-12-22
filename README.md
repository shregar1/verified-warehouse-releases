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

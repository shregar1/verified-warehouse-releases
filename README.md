# Verified warehouse releases

Two squads build Sales and Fulfillment products concurrently over a shared
TPC-H model. Readers pin a verified release, and a publication race demonstrates
why a candidate can pass its contract and still be stale.

## Run the demo

From the project directory, with [uv](https://docs.astral.sh/uv/) and Python 3.11
to 3.14 available:

```sh
uv run --locked python demo.py
```

The first run installs pinned DuckDB and its matching TPC-H extension, generates
SF1 locally, and publishes all four products. It stages a Sales candidate,
publishes a competing shared-model refresh, rejects the stale candidate, and
rebuilds Sales and Reporting on the new release. Then it prunes what neither the
active release nor a reader uses. Look for `REJECTED` and `RECOVERED` and
compare the release IDs on the `BASE`, `UPSTREAM RELEASE`, and `PINNED` lines.
Sales and Fulfillment print monotonic timestamps so their execution overlap is
visible.

The database defaults to `.demo/warehouse.duckdb`. Rerunning uses the existing
source snapshot and stages new artifact versions. Use `--db PATH` for a separate
database and `--scale 0.01` for a quicker run. Use a new path when changing
scale. At SF1, allow 1 GB of disk space and about 4 GB of memory, which the
process keeps until it exits. Initial dependency and extension installation can
require network access.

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
| `POST /refresh` with `{"products": [...]}` as `application/json` | Rebuilds those products and their consumers, then publishes |

Decimal values are returned as strings. One refresh runs at a time. Another that
arrives meanwhile gets 409 at once, so pause before retrying. A refresh is
answered when its build ends, about 8 s at SF1 on an idle machine, so give
clients a longer timeout than that. After a deploy that adds or changes a
product, send a refresh. Until then the server keeps serving the release it has,
and answers 404 for a product that release does not hold.

### Access

Set `WAREHOUSE_TOKEN` in the server's environment to require it as a bearer
token on every path but `/health`, the docs included:

```sh
curl -H "Authorization: Bearer $WAREHOUSE_TOKEN" http://127.0.0.1:8000/release
```

Without a token, any caller that reaches the port can read and refresh, so the
server logs a warning and refuses a `--host` beyond this machine. Set one
whenever a proxy or a tunnel forwards to the port. TLS, and limits on
connections and slow clients, belong to the proxy in front.

### Operation

Run the server under a supervisor that restarts it after any abnormal exit and
kills it when a stop takes too long. Let the supervisor start Python itself,
because a kill that reaches only `uv run` leaves the server running with the
file locked:

```sh
uv sync --locked
.venv/bin/python server.py
```

Use `/health` as the liveness check. It answers only once the first release is
published, so give a first start that long.

- `SIGTERM` or Ctrl-C finishes the requests in progress and exits with status 0.
  A later Ctrl-C can cut a refresh short: its client gets an error, although the
  new release may still publish. Further signals have no effect. Before the
  server accepts requests, `SIGTERM` ends it at once, and the next start builds
  again. In a container, that takes an init process, which `docker run --init`
  adds.
- It prunes before the first build and before each refresh, so the database
  stops growing after the first few.
- On a full disk it keeps serving the last release, and can restart there.
  Refreshes fail, and usually end the process, until there is space again.
- A refresh that fails can keep the space it wrote until a later one rebuilds
  `line_financials` or the server restarts, so restart a server whose refreshes
  keep failing.
- To back up, copy the database file after the server has stopped, or after
  `close()`, together with the `.wal` file beside it if there is one. After an
  abnormal exit, the newest releases can be in that file alone. Before
  restoring, delete the `.wal` file left beside the database, or DuckDB replays
  it over the copy.

## Use it from Python

`Warehouse.reader()` is the supported consumer interface. Each call opens a
session that pins a release and exposes product counts and sample rows.
`demo.py` is a complete example. The SQL in `products.py` is trusted: it runs as
written.

- **Ownership.** A `Warehouse` holds its database file until `close()`. A second
  process on the same file, the demo or a server included, fails at start.
  Create one `Warehouse` per database, and call `close()` after every other
  thread has finished with it, but never after an interrupt. While it runs, do
  not open the file any other way in that process, not even to copy it: closing
  that handle releases DuckDB's lock, and a second process gets in.
- **Pruning.** `prune()` drops every artifact version that neither the active
  release nor a live reader holds. Call it between builds: a build that it
  overtakes fails, and a candidate is refused publication. Freed space is
  reused, and the file may not shrink.
- **Events.** Builds, publications, and prunes go to the `warehouse` logger.
  Configure `logging` to see them.
- **Failures.** When anything stops a commit or a rollback, Ctrl-C included, the
  process exits with status 70 and the next start recovers, so run a long-lived
  coordinator under something that restarts it. End the process after any other
  interrupt too, without `close()`, which may then never return, so keep it out
  of a `finally`. `active()` tells whether an interrupted publication took
  effect.

## Run the tests

```sh
uv run --locked python -m unittest -v
```

Tests generate SF0.01 in isolated temporary databases. They cover competing
publishers and concurrent readers, stale or missing artifacts, changed product
definitions, schema and grain faults, pruning, and an independent Python check
of the monthly totals. They also exercise DuckDB memory exhaustion, failed
commits, and abrupt process exit on both sides of the publication commit, and
run the demo and the server as programs.

[Design note](design-note.pdf) · [OpenSpec requirements](openspec/specs/)

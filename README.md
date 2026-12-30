# Verified warehouse releases

[Engineering rules, request flow and repository structure](docs/rules.md)

Two squads build Sales and Fulfillment products concurrently over a shared
TPC-H model. Readers pin a verified release, and a publication race demonstrates
why a candidate can pass its contract and still be stale.

See [extended security settings](OPERATIONS.md#extended-origin-controls)
for TLS, signed reader tokens, encrypted requests, distributed quotas,
blocklists and audit logging.

## Application layout

Alpha follows the Lattice Pi package layout. `main.py` loads configuration,
opens one DuckDB owner and starts the coordinator. `startup.py` sets up logs
and publishes only if no release exists. `app.Application` assembles
the ten existing routes without starting a server.

| Location | Responsibility |
| --- | --- |
| `abstractions/`, `controllers/api/v1/` | Register request-scoped controllers with the original public paths and operation IDs |
| `decorators/access.py` | Require an explicit role on each controller and share that policy with middleware and OpenAPI |
| `configurations/`, `middlewares/` | Parse settings, validate service tokens, authorize and bound requests |
| `factories/`, `dependencies/` | Inject model classes into repositories and build services once per app |
| `dtos/request/`, `dtos/response/` | Validate HTTP bodies, define public payloads and serialize response envelopes |
| `dtos/orchestrator/` | Carry use-case inputs and separate refresh replay metadata from release data |
| `dtos/service/` | Define service commands, account results and refresh claims |
| `dtos/repository/` | Represent storage writes, credential records, session identities and replay records |
| `models/`, `exceptions/` | Define identities, products, releases and domain errors |
| `services/` | Manage accounts, admit refreshes, serve pinned reads and verify product contracts |
| `orchestrator/api/v1/` | Coordinate one operation per request with injected application services |
| `services/warehouse.py` | Own the database, schedule builds, pin readers and coordinate atomic publication |
| `repositories/`, `migrations/` | Execute SQLite and DuckDB statements and initialize the existing catalog |
| `constants/warehouse/`, `utilities/` | Define products, plan dependencies, bound traffic, trace requests and finalize transactions |
| `scripts/`, `tests/` | Run local tools, operations, simulations and regression tests |

Each controller receives a fresh orchestrator through FastAPI. Each orchestrator
declares one or more service dependencies. The application shares services so
concurrent requests use the same admission locks and budgets. For example, the refresh orchestrator enters admission, prunes
unreachable artifacts, builds a candidate and publishes the release. The
controller converts application exceptions into HTTP errors and wraps results
in the existing response envelope.

See the [dependency and factory chain](docs/rules.md#required-dependency-and-factory-chain)
for model, repository, service, orchestrator, middleware, exception, DTO and utility wiring.
Response DTO types come from the API declarations. Request bodies keep their
explicit validation schemas.

Middleware binds a per-request dependency cache that follows FastAPI thread
hops and warehouse workers. Standalone callers reuse local bindings.
`RepositoryDependency` calls `RepositoryFactory` on first use. The factory
reads the repository constructor's `Depends(ModelDependency(...))` declaration
and obtains the model class from `ModelFactory`. The default factories run
within the request trace. Authentication resolves the identity repository
before the user is known. The API and warehouse share one product repository
per request. SQLite initialization, warehouse ownership and admission controls
stay outside the request cache.

To substitute a class for one warehouse, pass
`repository_factory=RepositoryFactory(ModelFactory({Model.PRODUCT: CustomProduct}))`
to `Warehouse`. Add new domain classes to both registries and the model enum.

Alpha uses synchronous controller methods so FastAPI runs DuckDB and password
work off the event loop. The services and repositories expose warehouse and
account operations directly. They do not implement Lattice Pi’s generic async
service and tenant lookup interfaces. See [security scope](SECURITY-REVIEW.md)
for the controls that apply to this single-coordinator deployment.

Use `make run` with the credentials described below. `make test` discovers the
suite in `tests/`. `make check` adds a seeded simulation, and `make adversarial`
runs the suite, recovery stress test and all 100 seeds. See
[local Swagger instructions](OPERATIONS.md#testing-through-local-swagger)
for the paired operator interface.

Run the server with `make run` or `uv run --locked python main.py`.
Import `Application` from `app`, `Warehouse` from `services.warehouse`,
`PRODUCTS` from `constants.warehouse.product`, `Accounts` from `services.accounts`,
`Access` from `middlewares.access` and tracing helpers from `utilities.tracing`.
Regenerate the design note with `uv run --with reportlab python -m scripts.design_note design-note.pdf`.
Use [the deployment procedure](OPERATIONS.md) to
install the complete package tree in the supervised service directory.

### Testing individual layers

Each test module contains one test class. The folder under `tests/` matches
the source package. For example, `controllers/api/v1/releases.py` defines
several controllers. The tests for `RefreshController` live in
`tests/controllers/api/v1/test_refresh_controller.py`. Cross-layer regression
tests live with the layer whose behavior they exercise.

From the repository root, run a class or discover a package with the project
root as the import root.

```sh
uv run --locked python -m unittest -v tests.controllers.api.v1.test_refresh_controller.RefreshControllerTests
uv run --locked python -m unittest discover -s tests/orchestrator/api/v1 -t .
uv run --locked python -m unittest discover -s tests/repositories -t .
```

A refresh moves from `Refresh` to `RefreshInput` to `RefreshCommand`.
The repository persists a `ReplayKey` for keyed writes. The controller uses
`RefreshResult.replayed` for the response header and sends only release
data in the envelope. Operations without inputs do not require empty DTOs.
Warehouse entities retain their domain models.

## Run the demo

From the project directory, with [uv](https://docs.astral.sh/uv/) and Python 3.11
to 3.14 available:

```sh
uv run --locked python -m scripts.demo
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

**Migration:** `WAREHOUSE_TOKEN` is required even for localhost and now
grants read access only. Set a different `WAREHOUSE_OPERATOR_TOKEN` to
bootstrap accounts and run refreshes. Use a secret manager in production.
For a local run, generate fresh credentials in the current shell and keep
that shell available for authenticated calls.

```sh
export WAREHOUSE_TOKEN="$(openssl rand -hex 32)"
export WAREHOUSE_OPERATOR_TOKEN="$(openssl rand -hex 32)"
uv run --locked python main.py
```

This starts the coordinator as an HTTP server on `127.0.0.1:8000`, so other
programs query the warehouse without opening the DuckDB file. It takes the same
`--db` and `--scale` options as the demo, plus `--host` and `--port`, and
publishes a first release if the database has none. Interactive docs are at
`/docs`.

### Response contract

All ten JSON operations use the Lattice response envelope. Client code
should read the previous payload from `data`, including `data.access_token`
for login and `data.id` for releases. On errors, use the HTTP status,
`responseKey` and `responseMessage`. A successful health check looks like this.

```json
{
  "transactionUrn": "516b4643f8164b17b3d4a0a5db8a1cb6",
  "referenceUrn": "516b4643f8164b17b3d4a0a5db8a1cb6",
  "status": "SUCCESS",
  "responseMessage": "Service is healthy",
  "responseKey": "HEALTH_SUCCESS",
  "data": {"status": "ok"},
  "errors": [],
  "timestamp": "2026-12-30T06:10:00Z"
}
```

Every HTTP API request, including health checks and login where applicable,
must send one `X-Reference-ID`. Use 1–128 ASCII letters, digits or characters
from `._:-`. A missing, duplicate or invalid reference returns HTTP 400.
The server generates a transaction identifier for each attempt and returns it
in `X-Transaction-ID` and `X-Transaction-URN`. Both `X-Reference-ID` and
`X-Reference-URN` echo the validated client reference. Rejected references
produce empty reference headers.

Send exactly one `X-Device-Fingerprint` on every HTTP request, including health
checks and login. Use a server-issued `v1.<32 lowercase hex ID>.<64 lowercase hex HMAC>`.
This credential can be reused until key rotation. It proves issuance only.
It cannot attest physical hardware or replace user authentication.

For local testing, set the following in the server shell before startup.
Provision each client separately and share only its issued credential.

```sh
export ALPHA_DEVICE_HMAC_KEY="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
device="$(.venv/bin/python -m utilities.hmac)"
```

Production requires a private 32-byte signing key encoded as 64 hex characters.
Keep it stable across workers and separate from other apps. Without configuration,
development uses a process-local key unsuitable for separate clients.
The local Alpha supervisor provisions the paired Swagger proxy automatically.

`request.state.request_context` starts as `PreRequestContext`. After authentication,
`PostRequestContext` adds trusted user fields. Logs use `urn`, `reference_urn`,
`user_urn`, `user_type_code` and `tenant_urn`. Fields ending in `_id` stay
out of log bindings.
Alpha uses the verified role as `user_type_code` and sets `tenant_urn` to the
authenticated `user_urn`.
Service accounts can have null IDs. Both DTOs and logs use worker-specific
`hmac-…` digests for the device ID and optional retry key.
These digests cannot be used as device credentials.
Use the transaction URN for tracing. Keep secrets out of reference IDs.

Only `Idempotency-Key` is recognized for retries. This optional header accepts
1–255 characters from `A-Z a-z 0-9 : . _ ~ + / = -` without spaces.

For `POST /refresh`, send a unique key for each intended refresh. Retry with
the same key and product set for up to 24 hours. The same operator gets the
original release ID and manifest even after a restart or later publication.
A replay does not prune artifacts, spend build budget or change the active
release. A historical manifest does not pin old artifacts. Use a new key to
intentionally rebuild, or omit the header for the original behavior.

Keyed successes return `Idempotency-Replayed: false` on the first write and
`true` on retries. Each attempt gets fresh transaction and reference context.
An overlapping write or changed payload returns HTTP 409. Retry an in-progress
request with the same key. Failed writes that roll back leave the key available.

The paired Swagger client supplies a fresh reference automatically.
Failed requests return `FAILED` and an empty data object. Application
exceptions live in `exceptions/app/`. Controllers map them to HTTP through
`exceptions/http/`. See [upgrade steps](OPERATIONS.md#record-and-response-migration).

| Request | Result in data |
| --- | --- |
| `GET /health` | Public liveness only, `{"status":"ok"}` |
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

### Accounts and permissions

Only `GET /health` and `POST /auth/login` are public. Send
`Authorization: Bearer <token>` on every other request, including requests
for the documentation and schema. Use an HTTP client that can supply the
header when opening `/docs`. Never put a token in the URL.

| Request | Required access | Result |
| --- | --- | --- |
| `POST /auth/users` | Operator | Creates a user and returns their username and role (201) |
| `POST /auth/login` | Username and password | Returns `access_token`, `token_type` and `expires_in` in seconds |
| `GET /auth/me` | Any bearer | Returns the role and username (null for a service token) |
| `POST /auth/logout` | User session | Invalidates the current session |
| `DELETE /auth/users/{username}` | Operator | Removes another user and invalidates all their sessions |

Send JSON with `username` and `password` for both creation and login. For
creation, optionally add `role` (`reader` by default or `operator`). Use
3–64 lowercase ASCII letters, digits, dots, underscores or hyphens for a
username, starting with a letter or digit. Use 12–128 characters for a
password. Supply the following shape with a fresh secret via a trusted
client. Do not use the placeholder as a password.

```json
{"username":"sales.reader","password":"<generated secret>","role":"reader"}
```

Readers can fetch warehouse data. Only operators can refresh it and
manage users. Missing or invalid credentials return 401. Insufficient
permissions return 403. Service tokens are configured at startup. Rotate
them by changing the environment and restarting the server. Removing the
operator environment token does not disable previously created operators.

User sessions last eight hours and survive restarts. Alpha stores salted
scrypt password verifiers and session digests in `<db>.auth.sqlite3`.
Keep the directory private, protect this file separately from the DuckDB
snapshot and include it in offline backups. Restoring an older account
store can restore deleted users or revoked sessions. Clear restored
sessions and reconcile users before bringing the service back online.

### Request limits

Send JSON bodies up to 8 KiB within 10 seconds. Refresh accepts up to 32
names of at most 64 characters each. The single worker allows 64 concurrent
connections/tasks. Rolling one-minute budgets are shared across callers.
They allow 300 authenticated requests, 120 public health checks, 60 failed
bearer checks, 360 session lookups, 10 login attempts and 10 refresh
builds. At most two password computations run at once. Honor `Retry-After`
on 429 responses. See [deployment controls](SECURITY-REVIEW.md) before
routing external traffic.

### Operation

Run the server under a supervisor that restarts it after any abnormal exit and
kills it when a stop takes too long. Let the supervisor start Python itself,
because a kill that reaches only `uv run` leaves the server running with the
file locked:

```sh
uv sync --locked
.venv/bin/python main.py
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
`scripts/demo.py` is a complete example. The SQL in `constants/warehouse/product.py` is trusted: it runs as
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
  The service binds a request URN in [ILayer](abstractions/abstraction.py).
  Nested calls and worker threads inherit it. Search the private service log
  for the value of `X-Transaction-URN` or `X-Request-ID` to see parent steps,
  start and completion events, elapsed time and error types.
- **Failures.** When anything stops a commit or a rollback, Ctrl-C included, the
  process exits with status 70 and the next start recovers, so run a long-lived
  coordinator under something that restarts it. End the process after any other
  interrupt too, without `close()`, which may then never return, so keep it out
  of a `finally`. `active()` tells whether an interrupted publication took
  effect.

## Run the API simulation

From the Alpha project directory, run with Make and uv.

```sh
make simulation
SIMULATION_SEED=42 make simulation
```

The first command picks a seed and prints a replay command. The second
repeats a specific sequence of refresh targets. Release and artifact IDs
are unique to each run. To use an environment with the locked development
dependencies already installed, run `make simulation PYTHON=.venv/bin/python`.

The simulation calls all ten API operations in process against a temporary
SF0.01 DuckDB file. It needs no running server or Meridian checkout. First use
may download the TPC-H extension. The demo database is untouched. The simulation advances a test clock so
the 27 refreshes can run without sleeping. The stress test uses real time.

The 102 requests cover account creation, login, identity, permission denial,
logout, revocation, account deletion, invalid inputs, the first refresh after
a contract upgrade, repeated and duplicate targets, empty lists and 20 generated
refreshes. Each successful refresh checks exactly which products changed,
then reads the active release and monthly report back. The run stops on
the first failed check and exits nonzero on failure or uncovered operations.

## Run the adversarial tests

```sh
make adversarial
```

This opt-in command runs the repository tests, a concurrent failure and
recovery test, then 100 isolated simulations with seeds 1 through 100.
Allow several minutes. Up to four simulations run at once. The server
process test needs permission to bind a temporary loopback port.

The stress test pauses a build before publication, checks 40 reads,
40 conflicting refreshes and 40 invalid requests, then forces the build
to fail. It verifies recovery, checks 160 more reads across five refreshes
and reopens the database to confirm the last release persisted.

Each invocation prints its own ignored `.demo/adversarial-*/` directory.
It contains `suite.log`, `stress.log`, `results.csv` and a numbered log per
seed. A failed stage, timeout, incomplete run, repeated sequence or missing
product subset makes the command exit nonzero. To investigate, rerun a
specific seed or the stress test alone.

```sh
SIMULATION_SEED=42 make simulation
uv run --locked python -m unittest -v scripts.stress
```

See the [security review](SECURITY-REVIEW.md) before exposing the local
server through a proxy or tunnel.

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

[Operations and recovery](OPERATIONS.md)

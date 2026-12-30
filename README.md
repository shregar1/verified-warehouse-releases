# Alpha

**Alpha publishes sales and fulfillment data as one verified warehouse release.** A report can read
booked revenue and shipped line counts from the same release while the next one builds.

Sales and Fulfillment both depend on a shared calculation for each order line. If that calculation
changes halfway through a Sales refresh, the Sales totals can be correct for an input that is already
obsolete. Alpha checks the input versions again at publication. It rejects the stale result and keeps
the last good release available.

[Run the demo](#run-the-demo) · [Database canvas](#database-canvas) · [API canvas](#api-canvas) · [Run the server](#run-the-server) · [Python example](#use-it-from-python) · [Repository](#repository-structure) · [Security](#security-and-access) · [Rules](#engineering-rules)

## How it works

A single Python coordinator owns a DuckDB file. It builds four data products from a fixed TPC-H
snapshot. A product is a named dataset with an owner, a row key (its *grain*), a build query and a
separate query that checks the result. FastAPI exposes the catalog, sample rows and refresh operations.
SQLite stores local accounts and sessions alongside the warehouse.

| Product | Owner | One row per | What it measures |
| --- | --- | --- | --- |
| `line_financials` | Shared models | Order and line number | Net value after discount, ship date and mode, and whether receipt was on or before the commitment date |
| `daily_region_sales` | Sales | Order date and customer region | Lines booked and their net value, using the customer's nation and region |
| `daily_shipmode_performance` | Fulfillment | Ship date and ship mode | Lines shipped and lines received on time |
| `monthly_commercial_summary` | Reporting | Calendar month | Booked net value, shipped lines and on-time lines |

An order line booked in January and shipped in February contributes its net value to January and
one shipped line to February. Reporting combines the two monthly series with a full join and fills missing measures with
zero. The [product definitions](constants/warehouse/definitions.py) contain both versions of each
calculation, including the independent check against the source tables.

### From a refresh to a release

1. **Plan the work.** The [coordinator](services/warehouse.py) starts from the active release. It
   rebuilds requested products, products with missing or incompatible verification records, and their
   downstream consumers. A change to the dependencies, grain, build SQL or check SQL changes the contract.
2. **Build in dependency order.** Once the shared line model is ready, two workers can build Sales
   and Fulfillment concurrently. Reporting waits for both. Each new version gets its own DuckDB table
   named `artifact_<id>`.
3. **Verify each version.** Check the schema, require a unique non-null grain, then compare the result
   with the source calculation using `EXCEPT ALL` in both directions. This catches extra rows, missing
   rows and differences in duplicate counts. The artifact and its verification record commit together.
4. **Publish once.** A candidate holds the starting release ID and a proposed map of product names to
   artifact IDs. Under the publication lock, Alpha checks that the base is still current, every product
   is present and each artifact used the exact inputs in that map. One transaction writes the release,
   switches the active pointer and records any keyed refresh result.
5. **Read a stable version.** A reader pins the release map for its lifetime. New readers see the
   new release. A failed build leaves the active pointer alone, even if another worker has already
   finished an artifact.

For example, refreshing `daily_region_sales` also rebuilds `monthly_commercial_summary`. With valid
inputs, Alpha reuses `line_financials` and `daily_shipmode_performance`. Refreshing `line_financials`
rebuilds all four. An empty target list can publish a new release that reuses every artifact.

[Design note](design-note.pdf) · [Product registry](constants/warehouse/product.py) · [Behavior specifications](openspec/specs/)

## Run the demo

Use Python 3.11–3.14 and [uv](https://docs.astral.sh/uv/) from the repository root. The small demo
runs locally without a server or external database. Initial setup may download dependencies and the
DuckDB TPC-H extension.

```sh
uv sync --locked
uv run --locked python -m scripts.demo --db .demo/quickstart.duckdb --scale 0.01
```

The [demo](scripts/demo.py) deliberately races two publications. Read the log in this order.

| Output | What to check |
| --- | --- |
| `BASE` | A reader pins the starting release. Note its ID. |
| `UPSTREAM RELEASE` | A shared-model refresh publishes while a Sales candidate still references the base. |
| `REJECTED` | The older candidate passed its data checks but lost the publication race. |
| `RECOVERED` | Sales and Reporting rebuild against the new inputs and publish successfully. |
| `PINNED` | The original reader still reports the `BASE` ID after cleanup. |

The default demo uses `.demo/warehouse.duckdb` at scale factor 1. Allow at least 3 GB of free disk
space for source tables, record metadata, staged products and checkpoints, plus about 4 GB of memory.
Reusing a path reuses its snapshot. Choose a new file when changing scale, and give the server a
separate file if it runs alongside the demo.

## Database canvas

Alpha's combined model links five feature canvases in Rela. The 24 logical tables have 243 columns
and 26 relationships. The two SQLite foreign keys enforce account relationships. Other lines show
source joins, product inputs and references stored in JSON. Physical artifact counts change as
Alpha builds and retires versions.

[![Alpha’s linked database canvas in Rela with all 24 tables and 26 relationships](docs/alpha-db-combined-dark.jpg)](docs/alpha-db-combined-dark.jpg)

[Full-size combined canvas](docs/alpha-db-combined-dark.jpg) · [Browse all five features](docs/alpha-canvases.md#database-views)

Select a feature in the first column to open its full-resolution screenshot.

| Feature | Contents | How to read the links |
| --- | --- | --- |
| [TPC-H sources](docs/alpha-db-sources-dark.jpg) | Eight DuckDB source tables | Sales joins order lines to orders, customers, nations and regions. |
| [Publication](docs/alpha-db-publication-dark.jpg) | `source_snapshot`, `verified_artifact`, `release`, `active_release`, `refresh_replay` | Slot 1 identifies the active release. Its manifest maps each product to a verified table. Replay records retain the original release ID and manifest. |
| [Data products](docs/alpha-db-products-dark.jpg) | Four families of immutable artifacts | Each verification record captures the source, contract, input artifact IDs and checks. A candidate exists in memory until publication. |
| [Accounts](docs/alpha-db-accounts-dark.jpg) | SQLite `user_type_lk`, `users`, `sessions`, `revoked` in `<db>.auth.sqlite3` | Users reference a role. Sessions reference a user and are deleted with that user. External token revocations expire separately. |
| [Optional controls](docs/alpha-db-controls-dark.jpg) | PostgreSQL `public.alpha_audit`, MongoDB `blacklist`, Redis quota counters | These support audit, blocking and shared rate limits. The demo needs none of them. |

The [record migration](migrations/records.py) defines `urn`, `created_at`, `updated_at`, `is_deleted`
and `metadata`. The product API exposes the business columns. See the [catalog repository](repositories/warehouse/catalog.py)
for the representation of releases and [models](models/) for the objects used in Python.

## API canvas

The **Alpha API** collection groups ten requests under Accounts and Warehouse. Rela displays eight
requests per map page. The second page below shows how a reader checks the active release and an
operator publishes a new one.

[![Alpha API in Rela with both request folders and the GET release and POST refresh nodes](docs/alpha-api-releases-dark.jpg)](docs/alpha-api-releases-dark.jpg)

**Combined map** · [Requests 1–8](docs/alpha-api-map-dark.jpg) · [Requests 9–10](docs/alpha-api-releases-dark.jpg)

**Feature maps** · [Accounts](docs/alpha-api-accounts-dark.jpg) · [Warehouse](docs/alpha-api-warehouse-dark.jpg) · [Request editor](docs/alpha-api-request-dark.jpg)

Every operation requires `X-Reference-ID` and `X-Device-Fingerprint`, including health and login.
Protected calls also require `Authorization: Bearer <token>`. Operators have reader access.
Paths are relative to the server root. The `v1` directory in the source adds no URL prefix.

| Method and path | Minimum access | Successful result in `data` |
| --- | --- | --- |
| `GET /health` | Public | Catalog check returning `{"status":"ok"}` |
| `GET /products` | Reader | Declared owners, dependencies and grains by product name |
| `GET /release` | Reader | Active release `id` and its `artifacts` map |
| `GET /products/{name}` | Reader | `product`, `release`, `artifact`, `rows` and up to three ordered rows in `sample` |
| `POST /refresh` | Operator | Rebuild the requested `products` and their consumers. Return the new release ID and complete manifest. |
| `POST /auth/login` | Public | Exchange `username` and `password` for `access_token`, `token_type` and `expires_in` in seconds |
| `GET /auth/me` | Reader | Role and username, with a null username for service credentials |
| `POST /auth/logout` | Reader | Return `{"status":"signed out"}` after ending a session or revoking an external token. Service tokens cannot log out. |
| `POST /auth/users` | Operator | Create a user from `username`, `password` and optional `role`. Returns username and role with HTTP 201. |
| `DELETE /auth/users/{username}` | Operator | Return `{"removed":"<username>"}` and invalidate that user's local sessions. Operators cannot remove themselves. |

Other successes return HTTP 200. Decimal values are strings. A product count and its sample share one
pinned release. Two separate HTTP requests may see different releases. Compare their release IDs or
use one [Python reader](#use-it-from-python) when several reads must agree.

The [operation definitions](constants/api/definition/) together with the [request](dtos/request/)
and [response](dtos/response/) schemas specify the wire format.

## Run the server

After `uv sync --locked`, run these examples **in the same shell**. Use a local development shell
with OpenSSL and curl. Generate separate reader and operator tokens and issue a device credential
before starting Alpha. These temporary values are for this local run.

```sh
export WAREHOUSE_TOKEN="$(openssl rand -hex 32)"
export WAREHOUSE_OPERATOR_TOKEN="$(openssl rand -hex 32)"
export ALPHA_DEVICE_HMAC_KEY="$(openssl rand -hex 32)"
device="$(.venv/bin/python -m utilities.hmac)"

base=http://127.0.0.1:8011
.venv/bin/python main.py --host 127.0.0.1 --port 8011 --db .demo/api.duckdb --scale 0.01 &
alpha_pid=$!
```

Wait for Uvicorn to announce that it is listening. On a new database, startup publishes the first
release before serving requests. With no flags, `make run` uses `127.0.0.1:8000`,
`.demo/warehouse.duckdb` and scale factor 1.

### Check health and read a report

Pass headers to curl over standard input to keep their values out of the command arguments.

```sh
curl -fsS "$base/health" -H @- <<EOF
X-Reference-ID: demo.health
X-Device-Fingerprint: $device
EOF

curl -fsS "$base/products/monthly_commercial_summary" -H @- <<EOF
X-Reference-ID: demo.report
X-Device-Fingerprint: $device
Authorization: Bearer $WAREHOUSE_TOKEN
EOF
```

All ten operations wrap their result in the same envelope. For the health request, expect a response
like this, with a new transaction ID and timestamp.

```json
{
  "transactionUrn": "516b4643f8164b17b3d4a0a5db8a1cb6",
  "referenceUrn": "demo.health",
  "status": "SUCCESS",
  "responseMessage": "Service is healthy",
  "responseKey": "HEALTH_SUCCESS",
  "data": {"status": "ok"},
  "errors": [],
  "timestamp": "2026-12-30T06:10:00Z"
}
```

Read `data.access_token` after login and `data.id` after publication. On failure, inspect the HTTP
status, `responseKey`, `responseMessage` and `errors`. Failed envelopes have `status: FAILED` and
an empty `data` object.

### Refresh Sales and retry the same request

[Preview the JSON request and saved response in Rela](docs/alpha-canvases.md#refresh-request-and-response).
The following command sends two requests to your local server with the same key.

```sh
key="$(openssl rand -hex 16)"
for attempt in 1 2; do
  curl -isS "$base/refresh" -H @- --data '{"products":["daily_region_sales"]}' <<EOF
X-Reference-ID: demo.sales.$attempt
X-Device-Fingerprint: $device
Authorization: Bearer $WAREHOUSE_OPERATOR_TOKEN
Content-Type: application/json
Idempotency-Key: $key
EOF
done
```

Compare `data.id` in both responses. The first request waits for publication and returns
`Idempotency-Replayed: false`. The second returns the same release with `Idempotency-Replayed: true`.
Each attempt has its own transaction ID and echoes its client reference.

- **Retry a lost response** with the same operator, key and product set for up to 24 hours, including
  after a restart. Product order and duplicates do not affect the set. A replay skips pruning, building
  and publishing. Its manifest can outlive the physical artifacts.
- **Start a new refresh** with a new key. The key is optional and accepts 1–255 characters from
  `A–Z`, `a–z`, `0–9` and `:._~+/=-`. A rolled-back write leaves the key available for another attempt.
- **Handle contention** by checking the response key on HTTP 409. Explicit, non-overlapping product
  sets can build together in a batch of two. An empty set needs exclusive access. After a second build
  joins, both must finish before the next batch. Sales and Fulfillment can each rebuild Reporting, so
  publication still checks the base release. For `REFRESH_BUSY` or `IDEMPOTENCY_IN_PROGRESS`, wait
  and retry with the same key and body. For `RELEASE_CHANGED`, retry with that key and body against
  the winning release. For `IDEMPOTENCY_PAYLOAD_MISMATCH`, restore the original product set or use
  a new key for a different refresh.

The warehouse owns the admission lock. The first request in a batch prunes unused artifacts before
either build starts. Set client timeouts to cover verification and publication of a full rebuild.

Stop the example server from the shell that started it.

```sh
kill -TERM "$alpha_pid"
wait "$alpha_pid"
unset WAREHOUSE_TOKEN WAREHOUSE_OPERATOR_TOKEN ALPHA_DEVICE_HMAC_KEY device key alpha_pid base
```

## Use it from Python

Run this example with the project interpreter (`.venv/bin/python`). The reader acquired before the
refresh keeps its original view. A reader acquired after publication sees the new release.

```python
from pathlib import Path
from tempfile import TemporaryDirectory

from services.warehouse import Warehouse

with TemporaryDirectory() as root:
    warehouse = Warehouse(Path(root) / "warehouse.duckdb", scale=0.01)
    base = warehouse.publish(warehouse.build(warehouse.active(), ()))
    reader = warehouse.reader()

    candidate = warehouse.build(base, ("daily_region_sales",))
    current = warehouse.publish(candidate)

    assert reader.release.id == base.id
    assert warehouse.reader().release.id == current.id
    print(reader.count("monthly_commercial_summary"))
    warehouse.close()
```

Use one `Warehouse` per file and access it through that owner alone. Close it after all work and
worker threads finish normally. An interrupted operation can leave work running. End the process
after an interrupt and let the next start recover. Keep `close()` out of unconditional cleanup.

## Operations and recovery

- **Startup and shutdown.** Point a supervisor directly at `.venv/bin/python main.py` with a single
  worker. Allow time for first publication. `SIGTERM` or Ctrl-C drains requests. A second interrupt
  can cut off a response even if publication succeeds. Check the active release or retry with the
  original key. A commit or rollback failure exits with status 70 and requires a restart.
- **Retention.** The server runs `prune()` before the initial build and before each batch of refreshes.
  It keeps versions used by the active release or pinned by live readers, even across multiple
  refreshes. Pending candidates have no such protection. When using Python directly, prune between
  builds. DuckDB can reuse freed space without shrinking the file. After a contract change, run a
  refresh to publish compatible products.
- **Backups.** Stop the owner before copying the DuckDB file and any matching `.wal`. Back up the
  SQLite account store separately. Follow the [restore procedure](OPERATIONS.md#backup-and-recovery)
  to avoid mixing snapshots and logs. Clear restored sessions and reconcile accounts before reopening.
- **Tracing.** Search the private service log for `X-Transaction-URN`. The server returns the same
  identifier in `X-Request-ID` and `X-Transaction-ID`. `X-Reference-ID` and `X-Reference-URN` echo the
  valid client reference. Use a distinct reference for each attempt so retries are easy to trace.

See [Alpha operations](OPERATIONS.md) for installation, monitoring, credential rotation and recovery.

## Repository structure

A refresh enters the middleware chain, then moves through the controller, orchestrator, services
and repositories. On the way back, the controller extracts the replay flag for the HTTP header and
returns the release in the response body. Middleware adds correlation headers and records the outcome.

| Location | Responsibility |
| --- | --- |
| [main.py](main.py), [startup.py](startup.py), [app.py](app.py) | Parse runtime settings, open the warehouse, bootstrap a release and assemble the FastAPI application |
| [configurations](configurations/), [constants](constants/) | Validate settings and hold policy values, operation declarations and trusted warehouse SQL |
| [abstractions](abstractions/), [decorators](decorators/) | Define shared interfaces, route metadata, access policy and timing |
| [middlewares](middlewares/) | Check transport, headers, credentials and budgets. Bind request context, trace calls and finalize responses. |
| [controllers/api/v1](controllers/api/v1/), [orchestrator/api/v1](orchestrator/api/v1/) | Translate HTTP inputs and outputs, then coordinate the services needed for each use case |
| [dependencies](dependencies/), [factories](factories/) | Resolve collaborators in the correct scope. Keep warehouse ownership and admission limits shared across requests. |
| [dtos](dtos/) | Define the request, middleware, orchestrator, service, repository and response contracts |
| [services](services/) | Enforce account and release rules, plan builds and evaluate [verification results](services/verification.py) |
| [repositories](repositories/), [models](models/), [migrations](migrations/) | Map entities to storage, execute queries, own transactions and evolve persistent records |
| [utilities](utilities/), [exceptions](exceptions/) | Provide tracing, signing, scheduling helpers and separate application failures from HTTP errors |
| [scripts](scripts/), [tests](tests/), [workflows](.github/workflows/) | Run the demo, local tools, simulations, regression suite and scheduled checks |
| [docs](docs/), [openspec](openspec/) | Document the canvases, development rules, required behavior and change history |
| [Makefile](Makefile), [pyproject.toml](pyproject.toml), [uv.lock](uv.lock) | Define repeatable commands, supported Python versions and locked dependencies |

For a concrete path through the code, follow [RefreshController](controllers/api/v1/releases.py),
[the release orchestrators](orchestrator/api/v1/releases.py), [ReleaseService](services/releases.py)
and [the warehouse repositories](repositories/warehouse/). The [file index](docs/rules.md#file-reference)
describes individual modules.

## Security and access

### Credentials and request policy

- **Service access.** `WAREHOUSE_TOKEN` is required even on loopback and grants read access.
  A separate `WAREHOUSE_OPERATOR_TOKEN` enables initial user management and refreshes. Rotate
  service tokens by changing the environment and restarting. Named operators remain independent.
- **Accounts.** Usernames are 3–64 lowercase ASCII letters, digits, dots, underscores or hyphens
  and must start with a letter or digit. Passwords are 12–128 characters. The default role is
  `reader`. The other role is `operator`. SQLite holds salted scrypt verifiers and session digests.
  User sessions last eight hours and survive restarts.
- **Request identity.** Send one `X-Reference-ID` matching `[A-Za-z0-9:._-]{1,128}` and one signed
  `X-Device-Fingerprint`. Issue a credential for each client and keep `ALPHA_DEVICE_HMAC_KEY` private.
  A signature proves issuance only. It provides no hardware attestation or user identity.
- **Deployment.** Production requires a stable device signing key encoded as 64 hex characters.
  Set `WAREHOUSE_TLS_CERT` and `WAREHOUSE_TLS_KEY` for production or any non-loopback listener.
  `WAREHOUSE_ENV=production` disables `/docs`, `/redoc` and `/openapi.json`. In development they
  require authentication and both request headers. See [local Swagger](OPERATIONS.md#testing-through-local-swagger)
  before using the paired operator proxy, which acts on the running warehouse.

Use the [origin access policy](OPERATIONS.md#origin-access-policy) for allowed and denied networks
and blocked users. The [extended controls](OPERATIONS.md#extended-origin-controls) cover signed reader
tokens, encrypted request bodies, shared counters, blocklists and audit storage. Review
[the security boundaries](SECURITY-REVIEW.md) before exposing an origin. All ten operations currently
disable agent access.

### Limits and troubleshooting

JSON bodies have an 8 KiB limit and a 10-second read deadline. A refresh accepts up to 32 names of
at most 64 characters each. The worker allows 64 concurrent connections or tasks and at most two
password computations at a time.

The rolling one-minute limits allow 300 authenticated calls, 120 health checks, 60 failed bearer
checks, 360 credential lookups and 10 login attempts. Each app admits up to 10 refresh builds per
minute, including builds that fail or become stale. Successful replays skip that budget. Named accounts
also have a 100-request limit per user and a shared 100-request limit per peer.

| HTTP status | What to check |
| --- | --- |
| 400, 408, 413, 422 | Verify the two required headers, body read time, size and request schema. |
| 401, 403 | Check bearer validity, role and origin policy. |
| 404 | Check the user or look for the product in both the declared catalog and the published release. |
| 409 | Check for refresh conflicts, a duplicate username or an attempt to remove your own account. |
| 429 | Honor `Retry-After` before sending another request. |
| 500 | For `REFRESH_FAILED`, trace the transaction URN and check verification logs and available disk space. The previous release stays active. |
| 503 | Check for a missing active release or unavailable configured security service. |

## Engineering rules

The [engineering guide](docs/rules.md) is the full review checklist. These rules keep changes compatible
with existing readers and clients.

1. **Declare operations once.** Define method, path, schemas, status and access in
   [APIDefinition](constants/api/definition/). Place `@api(APIDefinition.OPERATION)` immediately
   above `@timer("controller")` on `handle`. Derive routing, OpenAPI and authorization from that definition.
2. **Keep the layer boundaries.** Controllers own HTTP. Orchestrators coordinate use cases.
   Services enforce business rules. Repositories own database calls and transactions through injected
   models. Use typed DTOs at each boundary. For example, a refresh passes from `Refresh` to
   `RefreshInput` to `RefreshCommand`.
3. **Register dependencies.** Follow the [factory chain](docs/rules.md#required-dependency-and-factory-chain).
   Register a new model with the model enum and `ModelFactory`, then bind the repository through
   `RepositoryFactory`. Preserve FastAPI's nested dependency graph, request cache and dependency
   overrides. Test cleanup on success and failure. Retain each package's `abstraction.py`, explicit
   exports and parent interface.
4. **Preserve release guarantees.** Alpha executes the trusted SQL in
   `constants/warehouse/definitions.py` as written. Update the build and independent reference query together.
   Test stale candidates, downstream rebuilds, pinned reads, failure recovery and safe retries.
5. **Protect request context.** Derive identity from verified credentials. Keep secrets, raw device
   credentials, retry keys, full bodies and internal ID fields out of logs. Propagate the transaction
   URN through workers and clear request state on every exit path.
6. **Keep code and specifications aligned.** Mirror source packages in `tests/`, use one test class
   per class-based test module and update affected [OpenSpec scenarios](openspec/specs/) and change
   records for multi-file changes. Follow the [import order](docs/rules.md#python-import-order) and
   [verification checklist](docs/rules.md#verification-and-review).

### Run the checks

| Command | Scope |
| --- | --- |
| `make check-imports` / `make sort-imports` | Inspect import order or apply the repository's ordering rules |
| `make test` | Run the regression suite against isolated databases |
| `make coverage` | Run the suite and recovery stress tests. Require 90% statement coverage across application code, scripts and migrations. |
| `SIMULATION_SEED=42 make simulation` | Exercise all ten API operations in process with a repeatable refresh sequence |
| `make check` | Check imports, run the tests and run one simulation |
| `make adversarial` | Run import checks, the suite, concurrent recovery stress and 100 simulations using seeds 1–100 |

The [simulation](scripts/simulation.py) makes 102 requests against a temporary SF0.01 warehouse,
including 27 successful refreshes. It checks which artifacts changed, reads back the published
release and fails if an operation was missed. Omit the seed to generate a new sequence.
The [adversarial runner](scripts/adversarial.py) writes logs and `results.csv` under
`.demo/adversarial-*/`. The server process tests require permission to bind a temporary loopback port.

Run a single layer or the recovery stress test when diagnosing a failure.

```sh
uv run --locked python -m unittest discover -s tests/repositories -t .
uv run --locked python -m unittest -v scripts.stress
```

[Continuous integration](.github/workflows/test.yml) runs tests and a simulation on Python 3.11 and
3.14. The [nightly workflow](.github/workflows/adversarial.yml) runs the longer adversarial checks.

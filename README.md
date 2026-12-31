# Alpha

**Alpha publishes sales and fulfillment data as one verified warehouse release.** A report can read
booked revenue and shipped line counts from the same release while the next one builds.

Sales and Fulfillment both depend on a shared calculation for each order line. If that calculation
changes halfway through a Sales refresh, the Sales totals can be correct for an input that is already
obsolete. Alpha checks the input versions again at publication. It rejects the stale result and keeps
the last good release available.

[Run the demo](#run-the-demo) · [Database canvas](#database-canvas) · [API canvas](#api-canvas) · [Run the server](#run-the-server) · [Python example](#use-it-from-python) · [Repository](#repository-structure) · [Security](#security-and-access) · [Rules](#engineering-rules) · [Testing engines](#simulation-and-adversarial-testing)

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
3. **Verify each version.** Check the schema and require a unique, non-null grain. Compare every
   business row with the independent source calculation by counting occurrences on both sides.
   Large line tables are checked one order ID range at a time to limit memory and temporary disk use.
   A missing, extra or changed row fails the build. The artifact and its verification record commit together.
4. **Publish once.** A candidate holds the starting release ID and a proposed map of product names to
   artifact IDs. Under the publication lock, Alpha checks that the base is still current, every product
   is present and each artifact used the exact inputs in that map. One transaction writes the release,
   switches the active pointer and records any keyed refresh result.
5. **Read a stable version.** Readers can look up the active release concurrently. A waiting
   publisher or cleanup job stops new lookups and waits for existing readers to register their pins.
   Each reader keeps its release for its lifetime. A failed build leaves the active pointer alone.

For example, refreshing `daily_region_sales` also rebuilds `monthly_commercial_summary`. With valid
inputs, Alpha reuses `line_financials` and `daily_shipmode_performance`. Refreshing `line_financials`
rebuilds all four. An empty target list can publish a new release that reuses every artifact.

[Design note](design-note.pdf) · [Product registry](constants/warehouse/product.py) · [Behavior specifications](openspec/specs/)

## Run the demo

With Python 3.11–3.14 and [uv](https://docs.astral.sh/uv/) installed, run this command from the
repository root. It generates synthetic TPC-H data at scale factor 1 in DuckDB and runs the full
release workflow locally. The first run may download dependencies and the DuckDB TPC-H extension.

```sh
uv run --locked python -m scripts.demo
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

For a faster run on a smaller dataset, use a separate database at scale factor 0.01.

```sh
uv run --locked python -m scripts.demo --db .demo/quickstart.duckdb --scale 0.01
```

## Assignment scope and additional features

The brief asks squads to build in parallel while readers see correct results. It specifies the
eight TPC-H tables and leaves product design and publication to us. Of the 24 logical entries
in the diagrams below, 16 support that workflow and eight support additional API features.

### What the assignment requires and how Alpha meets it

| Requirement | Alpha's design | Why it matters |
| --- | --- | --- |
| Generate TPC-H locally at scale factor 1 | DuckDB creates all eight source tables. `source_snapshot` records the dataset identity and scale. | Every squad builds and verifies against the same input snapshot. |
| Share a model across squads | `line_financials` calculates net value and delivery timing for each order line. | Sales and Fulfillment use the same definitions. A change to either calculation invalidates downstream results. |
| Build independent products in parallel | `daily_region_sales` and `daily_shipmode_performance` run concurrently once their shared input is ready. | Neither squad has to wait for the other to finish. |
| Combine products owned by different squads | `monthly_commercial_summary` combines booked revenue by order month with fulfillment metrics by ship month. | Reporting depends on both squads and must use compatible versions of their outputs. |
| Verify results before publication | `verified_artifact` records the source, contract, exact input versions and check results for each output. | The coordinator can reject a result that passed its checks against inputs that have since changed. |
| Keep reads consistent during rebuilds | `release` lists the versions that belong together. `active_release` selects the current list in one transaction. | New readers see a complete release. Existing readers can finish on the version they opened. |

### What we added for the API

The one-command demo runs entirely in DuckDB. It creates `refresh_replay` but leaves it empty.
The HTTP server adds local accounts in SQLite. PostgreSQL, MongoDB and Redis are optional.

| Additional storage | Why we added it |
| --- | --- |
| DuckDB `refresh_replay` | If a response is lost after publication, an operator can retry the same request with the same idempotency key without triggering another rebuild. |
| SQLite `user_type_lk` | Define reader and operator roles once so the API can distinguish viewing data from publishing a refresh. |
| SQLite `users` | Give each local user an individual account linked to a role. |
| SQLite `sessions` | Track active logins so users can sign out and sessions can expire. |
| SQLite `revoked` | Remember revoked external tokens across restarts until they expire. |
| PostgreSQL `public.alpha_audit` | Keep an audit trail of API activity separate from warehouse data. |
| MongoDB `blacklist` | Share access blocks across API instances so each enforces the same restrictions. |
| Redis quota counters | Share rate limits across API instances so switching instances does not reset a caller's allowance. |

## Database canvas

Alpha's combined model links five feature canvases in Rela. The 24 logical tables have 243 columns
and 26 relationships. The two SQLite foreign keys enforce account relationships. Other lines show
source joins, product inputs and references stored in JSON. Physical artifact counts change as
Alpha builds and retires versions.

The screenshots follow your GitHub theme. Use the **Light** and **Dark** links below each view to open
the full-size images.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-db-combined-dark.jpg">
  <img src="docs/alpha-db-combined-light.jpg" alt="All 24 Alpha tables and their 26 relationships across the five database features in Rela" width="100%">
</picture>

Full size · [Light](docs/alpha-db-combined-light.jpg) · [Dark](docs/alpha-db-combined-dark.jpg) · [Canvas gallery](docs/alpha-canvases.md#database-views)

| Feature | Contents | How to read the links |
| --- | --- | --- |
| [TPC-H sources](#tpc-h-sources) | Eight DuckDB source tables | Sales joins order lines to orders, customers, nations and regions. |
| [Data products](#data-products) | Four families of immutable artifacts | Each verification record captures the source, contract, input artifact IDs and checks. A candidate exists in memory until publication. |
| [Publication](#publication-and-replay) | `source_snapshot`, `verified_artifact`, `release`, `active_release`, `refresh_replay` | Slot 1 identifies the active release. Its manifest maps each product to a verified table. Replay records retain the original release ID and manifest. |
| [Accounts](#accounts-and-sessions) | SQLite `user_type_lk`, `users`, `sessions`, `revoked` in `<db>.auth.sqlite3` | Users reference a role. Sessions reference a user and are deleted with that user. External token revocations expire separately. |
| [Optional controls](#optional-controls) | PostgreSQL `public.alpha_audit`, MongoDB `blacklist`, Redis quota counters | These support audit, blocking and shared rate limits. The demo needs none of them. |

The [record migration](migrations/records.py) defines `urn`, `created_at`, `updated_at`, `is_deleted`
and `metadata`. The product API exposes the business columns. See the [catalog repository](repositories/warehouse/catalog.py)
for the representation of releases and [models](models/) for the objects used in Python.

### TPC-H sources

Follow `lineitem` through `orders` and `customer` to see how Sales assigns a region to each order.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-db-sources-dark.jpg">
  <img src="docs/alpha-db-sources-light.jpg" alt="The eight TPC-H tables with joins from line items to orders, customers, suppliers and parts" width="100%">
</picture>

Full size · [Light](docs/alpha-db-sources-light.jpg) · [Dark](docs/alpha-db-sources-dark.jpg)

### Data products

The shared line model feeds two daily products. Reporting joins their totals by calendar month.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-db-products-dark.jpg">
  <img src="docs/alpha-db-products-light.jpg" alt="The shared line model feeding Sales and Fulfillment, with both daily products feeding the monthly summary" width="100%">
</picture>

Full size · [Light](docs/alpha-db-products-light.jpg) · [Dark](docs/alpha-db-products-dark.jpg)

### Publication and replay

Follow the active release pointer to its manifest. A replay can still return the original manifest after a newer release goes live.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-db-publication-dark.jpg">
  <img src="docs/alpha-db-publication-light.jpg" alt="The active release pointer, release manifest, verified artifacts, source snapshot and replay records" width="100%">
</picture>

Full size · [Light](docs/alpha-db-publication-light.jpg) · [Dark](docs/alpha-db-publication-dark.jpg)

### Accounts and sessions

A user has one role and can have multiple sessions. Deleting the user removes those sessions.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-db-accounts-dark.jpg">
  <img src="docs/alpha-db-accounts-light.jpg" alt="SQLite users linked to roles and sessions, with a separate table for revoked tokens" width="100%">
</picture>

Full size · [Light](docs/alpha-db-accounts-light.jpg) · [Dark](docs/alpha-db-accounts-dark.jpg)

### Optional controls

The three stores operate independently. Alpha can run the local demo without any of them.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-db-controls-dark.jpg">
  <img src="docs/alpha-db-controls-light.jpg" alt="PostgreSQL audit records, MongoDB blocklist entries and Redis rate limits" width="100%">
</picture>

Full size · [Light](docs/alpha-db-controls-light.jpg) · [Dark](docs/alpha-db-controls-dark.jpg)

## API canvas

The **Alpha API** collection groups ten requests under Accounts and Warehouse. Rela shows up to
eight requests per page.

**Combined map** · [Requests 1–8](#collection-overview) · [Requests 9–10](#release-operations)

**Feature maps** · [Accounts](#accounts-api) · [Warehouse](#warehouse-api) · [Request editor](#refresh-request-and-response)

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

### Collection overview

The first page shows requests 1–8, covering all five account operations, health, the product catalog and product samples.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-api-map-dark.jpg">
  <img src="docs/alpha-api-map-light.jpg" alt="Requests 1–8 in Rela, covering the five account operations, health, product catalog and product sample" width="100%">
</picture>

Full size · [Light](docs/alpha-api-map-light.jpg) · [Dark](docs/alpha-api-map-dark.jpg)

### Release operations

Requests 9–10 show how a reader checks the active release and how an operator publishes a new one.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-api-releases-dark.jpg">
  <img src="docs/alpha-api-releases-light.jpg" alt="Requests 9–10 in Rela, showing GET /release and POST /refresh" width="100%">
</picture>

Full size · [Light](docs/alpha-api-releases-light.jpg) · [Dark](docs/alpha-api-releases-dark.jpg)

### Accounts API

Operators manage users. Each user can sign in, check their identity and sign out.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-api-accounts-dark.jpg">
  <img src="docs/alpha-api-accounts-light.jpg" alt="The five account requests for creating and removing users, signing in, checking identity and signing out" width="100%">
</picture>

Full size · [Light](docs/alpha-api-accounts-light.jpg) · [Dark](docs/alpha-api-accounts-dark.jpg)

### Warehouse API

The warehouse view brings all five operations together, from the public health check to the operator-only refresh.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-api-warehouse-dark.jpg">
  <img src="docs/alpha-api-warehouse-light.jpg" alt="The five warehouse requests for health, product definitions, samples, the active release and refreshes" width="100%">
</picture>

Full size · [Light](docs/alpha-api-warehouse-light.jpg) · [Dark](docs/alpha-api-warehouse-dark.jpg)

### Refresh request and response

The request editor shows a saved HTTP 200 response. Its release ID and artifact IDs let you check whether a retry returned the same result.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/alpha-api-request-dark.jpg">
  <img src="docs/alpha-api-request-light.jpg" alt="The POST /refresh JSON request and a saved HTTP 200 response with the release and artifact IDs" width="100%">
</picture>

Full size · [Light](docs/alpha-api-request-light.jpg) · [Dark](docs/alpha-api-request-dark.jpg)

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

[Preview the JSON request and saved response in Rela](#refresh-request-and-response).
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
at most 64 characters each. One worker admits 64 active HTTP requests and keeps up to 512 HTTP
connections open, including idle clients. A new socket beyond the connection cap closes immediately.
A client has ten seconds to finish sending request headers. Existing connections remain usable.
The two-refresh and two-password-computation limits are independent.

Set `--max-in-flight` and `--max-connections` on `main.py`, or use `WAREHOUSE_MAX_IN_FLIGHT` and
`WAREHOUSE_MAX_CONNECTIONS`. Flags override the environment. Both limits must be positive and the
request limit must fit within the connection limit.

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
| 503 | For `SERVER_BUSY`, wait for `Retry-After` before retrying. Otherwise check the release and configured security services. |

### Read performance and exports

Eligible product and release GETs use `HTTP_COMPRESSION=br,gzip` with
`HTTP_COMPRESSION_MIN_BYTES=1024`. Use `zstd,br,gzip` to add Zstandard, or `off`
to disable compression. Login and account responses stay outside this policy.
Small product samples normally remain uncompressed.

The warehouse uses a bounded, 60-second cache of up to 128 immutable results per
owner. Cache keys include the pinned artifact and operation. Each request still
checks authorization and resolves its own release and correlation IDs. HTTP responses
retain `Cache-Control: no-store`. To export a full product from a closed local database,
use a new output path in a trusted directory. The suffix selects CSV, JSON or Parquet.

```sh
uv run --locked python -m scripts.export --db .demo/warehouse.duckdb monthly_commercial_summary report.parquet
```

`HTTP_READ_TIMEOUT_SECONDS=30` bounds asynchronous reads until response headers.
Set 0 to disable. It does not interrupt an in-progress native query, a write or an
open stream. `HTTP_ADAPTIVE_TARGET_MS=0` keeps admission fixed. A positive target
adapts admission to read latency within the hard cap. Use `app.state.performance_snapshot()`
for worker counters and gauges. OpenTelemetry spans use the application's configured
provider. No exporter is configured by default.

### Local wrk benchmark

Install native `wrk` (`brew install wrk` on macOS). The default command starts a disposable
worker on `127.0.0.1` for each step and issues its own temporary credentials. The worker
receives no live database URLs, signing keys or tokens. Run from the repository root.

```sh
make wrk
make wrk WRK_ARGS="--mode overload -c 64 128 256 512 1024 2048 -t 8 -d 5"
make wrk-stress
```

`make wrk-stress` runs 1, 32, 64, 65, 100, 256, 512, 1,024 and 2,048 connections for
30 seconds each. Use `WRK_ARGS="--dry-run"` to preview the plan. When the requested thread
count does not divide the connection count, the runner uses the largest smaller divisor.

The default GET reads `/products/monthly_commercial_summary` from a temporary TPC-H SF 0.05
warehouse. To reuse a closed synthetic SF 0.05 snapshot, pass `--fixture /path/to/sample.duckdb`.
Only a private copy is opened. The capacity profile gives this worker's service reader a separate
one-million-GET rolling minute budget and suppresses INFO traces. It preserves authentication,
publication verification and the 64-request bound. The production entry point exposes no quota override.

The capacity profile allows at least 512 sockets and reserves 64 spare sockets above the
requested client count when needed. This lets the load generator exercise the 64-handler limit
without exhausting the connection budget first. Use the policy profile to test the normal limits.

```sh
make wrk WRK_ARGS="--policy -c 64 65 512 -d 5"
```

HTTP 429 and 503 responses ask the client to retry later. The server paces immediate retries
on reusable connections for one second after sending the rejection. Above 512 connections,
policy mode can report socket errors because the worker closes surplus connections.

Compare successful requests per second and 2xx latency across steps. The native distribution
mixes successes and rejections. The Lua script also reports separate p50, p95 and p99 values
using echoed request references and histogram bins with 0.5% relative precision. The runner checks a fresh read after each step and exits
nonzero on socket errors, unexpected responses, missing measurements, zero successes or failed
recovery. A 503 alone does not establish that the server recovered.

In capacity mode the post-load product must match the original data. Health requests always use
the normal public quota. Policy mode probes
`/health` after product reads or `/release` after health checks to avoid the depleted quota.
To use an existing development server, pass `--port 8011` and set `ALPHA_DEVICE_FINGERPRINT` to
an issued credential. Attached runs default to `/health`. For protected routes also pass `--path`
and provide `WAREHOUSE_TOKEN`. Attached steps share
that server's limits. A throttled recovery probe on an attached server stops the run.

#### Compare compression and load profiles

Run `uv sync --locked` before benchmarking. The compression profile uses a disposable
authenticated JSON fixture at `/_bench/payload`. The regular server never registers this
route. Each preflight checks the actual coding and the decoded bytes. The default comparison
requests identity, Gzip, Brotli and Zstandard separately. A configured allowlist also applies
to the isolated worker, so select matching codecs when overriding it.

```sh
make wrk-compression
HTTP_COMPRESSION=gzip make wrk-compression WRK_ENCODINGS="identity gzip"
make wrk-sustained
make wrk-spike
make wrk-soak
```

Normal load fails on any 429 or 503, fewer than `--min-rps` successful requests per second
or a successful p99 above `--max-p99-ms`. Defaults are 1 request/s and 250 ms.
CI uses a 25 request/s floor on the synthetic payload. Overload runs allow controlled
rejections and still fail on socket errors or failed recovery. The spike profile checks
normal load before and after a high-concurrency step on one worker. The soak profile
keeps one worker alive for five two-minute steps. Compare successful latency and CPU
alongside wire bytes. A smaller body alone does not establish a faster response.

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
| `make check-docstrings` | Validate package, file, class and callable documentation |
| `make test` | Run the regression suite against isolated databases |
| `make coverage` | Run the suite and recovery stress tests. Require 90% statement coverage across application code, scripts and migrations. |
| `SIMULATION_SEED=42 make simulation` | Exercise all ten API operations in process with a repeatable refresh sequence |
| `make check` | Check imports and docstrings, run the tests and run one simulation |
| `make adversarial` | Run import checks, the suite, concurrent recovery stress and 100 simulations using seeds 1–100 |

## Simulation and adversarial testing

### Simulation engine

Run `make simulation` for one reproducible journey through all ten API operations.
The [engine](scripts/simulation.py) creates a temporary DuckDB warehouse at TPC-H SF0.01
and calls the application in process. A test clock spaces out requests without
changing the production rate limits or making the test wait. You can leave the local server stopped.

Each run makes **102 requests**, including 27 successful refreshes. The engine checks
login, permissions, logout and invalid requests. After each accepted refresh it compares
artifact IDs against an independent list of expected changes, reads back the active
release and checks that the monthly report belongs to it.

The first two requests for `monthly_commercial_summary` illustrate why the starting
state matters. The first upgrades deliberately outdated verification records for all
four products. The second must change only the monthly artifact. A successful response
with an unnecessary rebuild fails the simulation.

A passing run ends with `102 passed, 0 failed, 0 uncovered operations`. The runner prints
the seed so you can repeat the same selection of products.

### Adversarial testing engine

Run `make adversarial` before changing publication, recovery or retry behavior.
The [runner](scripts/adversarial.py) checks import order and runs the regression suite,
then [tests recovery under concurrent traffic](scripts/stress.py). It interrupts a
build before publication, checks that readers still see the last good release, retries,
and verifies the committed result after reopening the database. Process tests need
a temporary loopback port.

The runner then executes seeds 1–100 with up to four workers. Each seed combines seven
fixed refresh cases with 20 generated selections. A passing batch requires **10,200
successful requests, 100 distinct generated sequences and all 16 product subsets**,
including the empty selection. These counts measure the tested cases. They do not
cover every possible ordering of concurrent requests.

The command prints its results directory under `.demo/adversarial-*/`. Use `suite.log`
for regression failures, `stress.log` for recovery failures and `results.csv` to find
a failing seed. For example, open `42.log` and repeat that journey with the same seed.

```sh
SIMULATION_SEED=42 make simulation
```

Run a single layer or the recovery stress test when diagnosing a failure.

```sh
uv run --locked python -m unittest discover -s tests/repositories -t .
uv run --locked python -m unittest -v scripts.stress
```

[Continuous integration](.github/workflows/test.yml) runs tests and a simulation on Python 3.11 and
3.14. The [nightly workflow](.github/workflows/adversarial.yml) runs the longer adversarial checks.

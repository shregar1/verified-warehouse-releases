# Alpha operations

## Running instance

The macOS LaunchAgent `com.alpha.verified-warehouse` runs one Python
supervisor and one Uvicorn worker on `127.0.0.1:8000`. It starts when the
user logs in. Sleep, logout, power loss and loss of this Mac interrupt
service. Do not point another worker at this DuckDB file.

The deployed app and data are separate from this checkout. The live directory
is `~/Library/Application Support/Alpha`. Its `data/warehouse.duckdb` began
as a copy of the stopped demo with its matching WAL. The two databases now
evolve independently. Never overwrite live data during a code update.

```sh
root="$HOME/Library/Application Support/Alpha"
label="gui/$(id -u)/com.alpha.verified-warehouse"
launchctl print "$label"
cat "$root/status.json"
tail -30 "$root/logs/service.log"
```

Treat status older than three minutes, a false readiness or backup flag, or
low free disk space as an alert. The monitor checks public health, anonymous
rejection, the operator role and an authenticated release once per minute.
After a failure it retries every ten seconds. Three consecutive failures cause
a restart. Child exit also causes launchd to restart the supervisor. Logs and
status are local. No external paging service has been configured.

## Service logs and independent health checks

The supervised worker writes to `logs/service.log` and its supervisor writes to
`logs/supervisor.log`. Each rotates at 32 MiB with six prior files. The logs
are owner-only. New launch agents reserve `logs/bootstrap.log` for startup
output on stdout and stderr. Existing installations should point those two
streams away from `service.log` before enabling rotation. Previously written
records can contain unmasked values. Existing files are not rewritten.

Run `.venv/bin/python -m scripts.watchdog` independently every minute. It exits
nonzero for a missing or unreadable status, a timestamp in the future or over
180 seconds old, a missing release, a failed readiness check, or less than
2 GiB free. Override the root with `ALPHA_ROOT` and the disk threshold with
`ALPHA_MIN_FREE_BYTES`. With `ALPHA_HEARTBEAT_URL` configured, only a healthy
check sends an empty HTTPS POST. Use a private environment file for the URL.
Configure the recipient to alert on missed heartbeats, including when the
machine is down. Without a recipient the command checks local health only.

## Credentials and startup

The private `credentials.json` contains two distinct random 256-bit service
tokens. Keep its mode at 0600. The agent reads the file on startup and passes
the values to the server in its environment. Do not copy credentials into
the repository, plist, URLs, backup snapshots or test logs. Rotating service
tokens does not revoke independent user sessions.

To verify the local development reader without printing a token, run from the root
of this repository.

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
import json
from scripts.operate import probe
root = Path.home() / "Library/Application Support/Alpha"
keys = json.loads((root / "credentials.json").read_text())
print(probe(keys["WAREHOUSE_TOKEN"], keys["WAREHOUSE_OPERATOR_TOKEN"],
            fingerprint=(root / "swagger-device").read_text().strip()))
PY
```

For maintenance, stop the agent, confirm the child is gone, update the
application, then bootstrap it again. Run these commands from the checkout.

```sh
root="$HOME/Library/Application Support/Alpha"
agent="$HOME/Library/LaunchAgents/com.alpha.verified-warehouse.plist"
launchctl bootout "gui/$(id -u)/com.alpha.verified-warehouse"
# Wait for the worker to release the database before proceeding.
lsof "$root/data/warehouse.duckdb"
```

With the worker stopped and the existing data and credentials preserved,
install the reviewed commit from the repository root. The archive contains
the entire server package tree. The supervisor now launches `main.py`.
The existing DuckDB, SQLite and credential files stay outside `app/`.

```sh
umask 077
# Keep the old code for rollback and avoid leaving removed modules in app.
if [ -d "$root/app" ]; then
  previous=$(mktemp -d "$root/previous.XXXXXX") || exit 1
  mv "$root/app" "$previous/app" || exit 1
fi
mkdir -p "$root/app"
git archive HEAD -- main.py app.py startup.py \
  pyproject.toml uv.lock abstractions configurations \
  constants controllers decorators dependencies dtos exceptions factories middlewares migrations \
  models orchestrator repositories services utilities scripts/__init__.py scripts/abstraction.py scripts/operate.py scripts/watchdog.py \
  | tar -xf - -C "$root/app"
(cd "$root/app" && uv sync --locked --no-dev --python 3.14)
(cd "$root/app" && .venv/bin/python main.py --help)
launchctl bootstrap "gui/$(id -u)" "$agent"
```

For a newly provisioned replacement Mac, restore verified data and provision
new service credentials first. If the agent has never been installed, use
`uv run --locked python -m scripts.launch_agent` instead of the last command.

## Backup and recovery

The first start each UTC day makes a local snapshot. At midnight UTC the
supervisor gracefully stops the child for a brief maintenance window. It
copies DuckDB with any matching WAL, backs up SQLite, clears copied sessions,
and verifies both databases before renaming the directory into
`backups/YYYY-MM-DD`. On a same-day restart it rechecks the published copy
read-only against its own `release.txt`. The live release can be newer.

Verification checks the source ID, recorded dependencies, contract results
and row counts of published tables, SQLite integrity and absence of sessions.
It does not recompute every product value. The supervisor keeps seven daily
snapshots and retries backup failures after an hour.

If `backup_ok` is false, the watchdog withholds its heartbeat. Inspect the service log. A damaged daily directory
stays in place and blocks replacement. Stop the agent, move that directory
to a private location outside `backups/` for investigation and restart the
agent. Confirm that today's snapshot passes before relying on it.

### Restore a snapshot

1. Stop the service. Keep the old data directory intact for rollback.
2. Copy the selected backup into a fresh private staging directory. Never
   mix WAL files from different snapshots. From the checkout, set `staging`
   to the copied directory and run the following check. Stop on any error.

   ```sh
   uv run --locked python - "$staging" <<'PY'
   import sys
   from pathlib import Path
   from scripts.operate import verify

   folder = Path(sys.argv[1]).resolve(strict=True)
   expected = (folder / "release.txt").read_text().strip()
   if verify(folder) != expected:
       raise SystemExit("Release marker mismatch")
   print("Verified release", expected)
   PY
   ```

3. Review restored accounts and remove revoked users before reopening access.
   Replace the data directory as a unit, keeping owner-only permissions.
4. Bootstrap the agent. Verify release ID, an authenticated product read,
   and anonymous rejection. Do not promote two writers during recovery.

Local backups do not survive loss of the disk. For host-level resilience,
replicate verified snapshots to a separate encrypted private store with
[retention locks](https://developers.cloudflare.com/r2/buckets/bucket-locks/).
Keep credentials and decryption keys separately. Test a restore on a clean
host and fence the old writer before enabling the replacement. Cloudflare
[Tunnel replicas](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/configure-tunnels/tunnel-availability/)
protect the connection path only. They do not replicate either database.

## Continuous checks

The [nightly workflow](.github/workflows/adversarial.yml) runs `make adversarial`
at 22:47 UTC (04:17 India time) and supports manual dispatch. It keeps
per-seed results and logs for 14 days. GitHub [runs schedules from the
default branch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule).
Verify a successful hosted run after merge. Local runs need no production
credentials.

Use [outcome-based checks](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)
for recovery. Check the release actually being served after restarting,
the data in the backup and whether access was revoked. Neither an AI
provider nor an external decision service is required to restart Alpha.

## Testing through local Swagger

Run `make swagger-assets` once to install the pinned Swagger UI package, then
`make swagger` from this checkout. Open the printed loopback address and enter
the single-use code within five minutes. Keep that terminal running. The client
stops after one hour or when you press Ctrl-C. Reloading the same tab retains
the session. Close the tab and stop the command when finished.

The paired window has operator access to the live local service. Swagger's
Authorize button can override it with a user session. Clearing that override
returns to operator access. The monthly summary is the default refresh example.
Review the body before executing. The UI shows the HTTP status and request ID.
Search for that ID in `~/Library/Application Support/Alpha/logs/service.log`
to match the request to its build, verification and publication events.
A PRUNED line counts discarded versions. REUSED lists unchanged artifacts.

## Origin access policy

The listener defaults to loopback. Uvicorn ignores forwarded headers.
Set these optional environment variables before starting the coordinator.
The supervisor passes its environment to the worker. Changes require restart.

- `WAREHOUSE_ALLOWED_CIDRS` accepts comma-separated peer networks, for example
  `127.0.0.0/8,::1/128`. Include the local monitor address when restricting access.
- `WAREHOUSE_DENIED_CIDRS` overrides allowed networks.
- `WAREHOUSE_BLOCKED_USERS` lists comma-separated usernames denied at sign-in
  and on existing sessions. Remove the account to permanently revoke sessions.
- `WAREHOUSE_ENV=production` disables OpenAPI and both documentation pages.
  The default local mode supports authenticated Swagger.

Invalid entries abort startup. The named-account quota is 100 authenticated
requests per rolling minute per account and peer. Service traffic shares the
existing overall cap of 300 requests per minute. Monitor logs are private and
can include the authenticated username.

## Extended origin controls

Use separate credentials and databases for each environment. Supply secrets
through the process environment and owner-readable files outside the checkout.
Restart after changing settings. Leave integration variables unset for a
standalone local demo. Run tests from a clean shell without deployment settings.

| Configuration | Behavior |
| --- | --- |
| `WAREHOUSE_TLS_CERT`, `WAREHOUSE_TLS_KEY` | PEM chain and matching private key. Required for production mode or a non-loopback listener. Use a certificate with IP SAN 127.0.0.1 for the local supervisor. |
| `WAREHOUSE_TLS_CA` | Optional CA file for the supervisor and Swagger connection to the HTTPS origin. Otherwise they use system trust. The paired UI itself remains loopback-only HTTP. |
| `WAREHOUSE_JWT_ISSUER`, `WAREHOUSE_JWT_AUDIENCE`, `WAREHOUSE_JWT_PUBLIC_KEY` | Configure all three together. The last is a PEM public key path. Only RS256 with an RSA key of at least 2048 bits is accepted. |
| `WAREHOUSE_ECDH_KEY` | P-256 PEM private key path. Requires encrypted JSON for login, user creation and refresh. The default Swagger examples send plaintext and will receive HTTP 400 in this mode. |
| `WAREHOUSE_REDIS_URL` | Dedicated Redis database for shared minute counters. Use a private Unix socket or verified TLS. The existing rolling admission limits still apply. |
| `WAREHOUSE_MONGO_URI` | Include a database name. Grant read access to its `blacklist` collection. Use TLS and constrain the service account to the required collection. |
| `WAREHOUSE_AUDIT_DSN` | Apply [audit.sql](migrations/audit.sql) separately as the schema owner. Grant the worker role schema usage and INSERT on `public.alpha_audit`. Use a private local socket or verified TLS. |

Only configure a trusted issuer authorized to read the entire warehouse.
External access tokens need `iss`, `aud`, `sub` (an Alpha-format username),
`jti`, integer `iat` and `exp`, and `token_use` set to `access`. Maximum
lifetime is eight hours. External roles cannot grant operator access.
Logout records a digest of issuer and token ID in SQLite until expiry.
Manage external accounts at the issuer. After restoring an older SQLite
snapshot, invalidate outstanding external tokens before reopening access.

Distribute the ECDH server public key through a trusted channel. Lattice
clients send `encrypted` set to true, `algorithm` set to `AES-GCM`, the
base64 IV and payload, and a base64 DER public key in either
`client_public_key` or `X-Client-Public-Key`. The wire limit is 8192 bytes.
Use TLS as well. The envelope alone does not authenticate a caller or
prevent replay.

MongoDB documents have a `type` of `ip`, `device` or `user`, a string
`value` (network, device ID or username) and optional BSON date `expires_at`.
IP ranges use canonical CIDR. Device headers are optional hints. A device
identifier cannot establish identity. Each lookup supports up to 10,000 active
matching entries and rejects requests beyond that bound. Changes apply on
the next lookup. Configured store admission failures return 503. A failed
completion write after an operation is logged locally and cannot undo the
operation. Reconcile unmatched starting rows against the local log by URN.

### Request tracing

The server generates the URN, ignoring supplied correlation IDs. The
`ILayer` base binds Loguru fields for the URN, channel and parent operation.
Request-scoped context follows FastAPI work and warehouse worker threads.
Each instrumented step emits `event=starting` and `event=completed` with
the same parent. Completion records elapsed milliseconds and the outcome,
including exception types. Inspect the HTTP status for the final result.
A handled rejection can complete the HTTP middleware normally.

## Record and response migration

Stop the previous coordinator and keep a recovery copy of both databases and
any DuckDB WAL together. Allow free space for a second warehouse during the
upgrade. For large databases run initialization offline before enabling the
supervisor's readiness deadline. In the installed app directory, with the
worker stopped and the usual scale of 1, run this once.

```sh
.venv/bin/python - <<'PY'
from contextlib import closing
from pathlib import Path
from services.warehouse import Warehouse
from repositories.accounts import AccountRepository
path = Path("../data/warehouse.duckdb").resolve()
assert path.is_file() and Path(str(path)+".auth.sqlite3").is_file()
with closing(Warehouse(path, 1)) as warehouse:
    warehouse.checkpoint()
AccountRepository(str(path)+".auth.sqlite3")
PY
```

The upgrade retains the active release and artifact names. Legacy rows get
migration timestamps when original dates are unavailable. New immutable
warehouse rows receive their own UUIDs and UTC timestamps at build time.
The product API omits the five storage fields. Pruning, account removal and
session revocation retain their previous physical deletion behavior.

Local users now reference `user_type_lk.id` through `user_type_id`. The
lookup stores the two role codes, display labels, descriptions and common
record fields. No named administrator is seeded. Roll back the application
and the pre-upgrade database pair together if required.

For managed stores, apply `migrations/audit.sql` as the PostgreSQL schema
owner. Audit correlation now uses `request_urn`. A distinct UUID `urn`
identifies each phase row. Run `uv run --locked python -m migrations.blocklist`
with a migration credential for an Alpha-owned MongoDB database after
updating all blocklist writers to include the fields returned by
`models.record.Record().document()`. The migration refuses to overwrite
a different validator. The API runtime needs only read access. Redis quota
keys upgrade from counters to hashes on access, retaining the count and
remaining lifetime. Stop older writers before switching formats.

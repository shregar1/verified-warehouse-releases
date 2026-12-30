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

## Credentials and startup

The private `credentials.json` contains two distinct random 256-bit service
tokens. Keep its mode at 0600. The agent reads the file on startup and passes
the values to the server in its environment. Do not copy credentials into
the repository, plist, URLs, backup snapshots or test logs. Rotating service
tokens does not revoke independent user sessions.

To verify the deployed reader without printing a token, run from the root
of this repository.

```sh
.venv/bin/python - <<'PY'
from pathlib import Path
import json
from scripts.operate import probe
keys = json.loads((Path.home() / "Library/Application Support/Alpha/credentials.json").read_text())
print(probe(keys["WAREHOUSE_TOKEN"], keys["WAREHOUSE_OPERATOR_TOKEN"]))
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
mkdir -p "$root/app"
git archive HEAD -- main.py application.py startup.py server.py accounts.py access.py \
  warehouse.py products.py tracing.py pyproject.toml uv.lock abstractions configurations \
  constants controllers decorators dependencies dtos exceptions factories middlewares migrations \
  models orchestrator repositories services utilities scripts/__init__.py scripts/operate.py \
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

If `backup_ok` is false, inspect the service log. A damaged daily directory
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

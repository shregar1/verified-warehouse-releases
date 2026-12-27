# Release the warehouse

The supplied deployment targets a Linux host with systemd and a same-host TLS ingress. One coordinator, `warehouse.service`, owns the warehouse database. It runs as a single worker and keeps the database, its lock and its backups in the state directory, `/var/lib/warehouse`. A second coordinator cannot open the same database, so run one per database. The workflow installs a wheel with the AWS extra and locked, hash-checked dependencies. The [MCP workers](mcp.md#deploy-as-a-service), one for each agent, have their own service units, release roots and credentials, and install from the same bundle.

## Prepare staging and production

Use separate hosts, warehouse databases, PostgreSQL databases, Redis namespaces, service accounts, host environment files and signing keys. Choose matching infrastructure for staging and production. Before adopting the workflow, verify the networking, retention, restore and traffic assumptions with the operators.

1. Install system Python 3.13 and uv 0.11.6. Use a system interpreter visible outside home directories. Create the unprivileged `warehouse` service user and a separate release operator. The operator needs write access to `/srv/warehouse`, read access to the host environment files, and permission to stop, start, restart and reset `warehouse.service` and to start and stop `warehouse-check@*.service`, and nothing else. Keep releases read-only to the service user.
2. Install [warehouse.service](../deploy/warehouse.service) and [warehouse-check@.service](../deploy/warehouse-check@.service) under `/etc/systemd/system`, reload systemd and enable `warehouse.service`. systemd creates `/var/lib/warehouse` for the service user. The first activation supplies `/srv/warehouse/current`.
3. Bind the ingress to the loopback service on port 8000. Keep `HOST` and `PORT` at their defaults, because the release checks call `http://127.0.0.1:8000`. Restrict probe and metrics routes to the infrastructure network. Set HTTPS headers, an IP limit before authentication and upstream timeouts above 30 seconds, since a request for the status of a run can wait 25 seconds. An ingress serving a prefix should strip it upstream and set `UVICORN_ROOT_PATH` to that prefix.
4. Place runtime settings in `/etc/warehouse/runtime.env`. Use plain single-line values compatible with systemd and dotenv, and exactly one unquoted line `WAREHOUSE_STAGE=staging` or `WAREHOUSE_STAGE=production`. Store the file outside source control.
5. Set up [Prometheus, alerts and Grafana](monitoring.md) and test notification delivery. Monitor the host's disk, memory and service restarts.

### Required runtime settings for this workflow

```dotenv
WAREHOUSE_ENV=production
WAREHOUSE_STAGE=staging
WAREHOUSE_INGRESS_URL=https://warehouse.example.org
WAREHOUSE_LOCAL_DIR=/var/lib/warehouse
WAREHOUSE_DATABASE=/var/lib/warehouse/warehouse.duckdb
WAREHOUSE_MEMORY_LIMIT=8GB
WAREHOUSE_SOURCE=TPCH
WAREHOUSE_SCALE=1
WAREHOUSE_CONFIG_DIR=/etc/warehouse
TRUSTED_PROXY_CIDRS=127.0.0.1/32
# Fill in the secrets.
JWT_SECRET=
JWT_REFRESH_SECRET=
METRICS_TOKEN=
```

| Setting | Purpose |
| --- | --- |
| `WAREHOUSE_ENV=production` | Enforces production checks in both environments. The units set it as well, and an installed release refuses to serve with another value (exit 78). Keep the line here: the release checks read this file only. |
| `WAREHOUSE_STAGE` | `staging` or `production`, naming the host. |
| `WAREHOUSE_INGRESS_URL` | Trusted HTTPS origin and optional prefix for this host. Only loopback permits HTTP. Forward `Authorization` and the two release response headers on `/ready` and disable caching. |
| `WAREHOUSE_LOCAL_DIR` | The state directory. Without PostgreSQL the access logs are kept there, so it has to be absolute. |
| `WAREHOUSE_DATABASE` | Absolute path of the warehouse database, by default `warehouse.duckdb` in `WAREHOUSE_LOCAL_DIR`. Backups go to `backups` beside it, or to `WAREHOUSE_BACKUP_DIR`. A MotherDuck database is `md:<name>`, with `WAREHOUSE_ALLOW_MOTHERDUCK=true`, `MOTHERDUCK_TOKEN` and `WAREHOUSE_BACKUP_INTERVAL_SECONDS=0`. |
| `WAREHOUSE_MEMORY_LIMIT` | Memory limit of the warehouse engine, such as `8GB`. There is no default in production. |
| `WAREHOUSE_SOURCE`, `WAREHOUSE_SCALE` | The data of the source snapshot: `FIXTURE`, or `TPCH` at this scale factor, which needs the DuckDB TPC-H extension. A coordinator whose snapshot has another kind or scale does not start (exit 78). |
| `JWT_SECRET`, `JWT_REFRESH_SECRET` | Independent secrets with at least 32 bytes of randomness. Configure the matching issuer and audience. See [token claims](../README.md#deploy). |
| `METRICS_TOKEN` | Separate random bearer credential of at least 32 ASCII characters. |
| `WAREHOUSE_CONFIG_DIR` | Directory with `auth/agent/config.json`, the [agent key hashes](mcp.md#configure-the-api), readable by `warehouse`. With `MONGO_URL` the configuration is read from MongoDB instead. |
| `TRUSTED_PROXY_CIDRS` | The ingress addresses that supply client IPs. |

These are optional:

- `DATABASE_URL`: a writable PostgreSQL primary for the access logs. The runtime role needs USAGE on schema public and INSERT on `public.transaction_log` and `public.staff_access_log` (migration 0001). Without it the logs go to `middleware.sqlite3` in the state directory, which nothing prunes or copies.
- `REDIS_URL` or `RATE_LIMIT_REDIS_URL`: a shared quota store. Give each deployment a different `REDIS_PREFIX`. Preflight checks that two clients of a configured store share a quota with the actual limiter script, which needs the sorted-set, expiry and server-time commands.

With PostgreSQL, also put the migration role's `DATABASE_URL` and the same `WAREHOUSE_STAGE` line in `/etc/warehouse/migration.env`. Both roles must target the same host, port and database. Specify an explicit TCP host (the port defaults to 5432), or a hostless URL such as `postgresql://role@/warehouse?host=/run/postgresql&port=5432` with a single absolute socket directory and port. The only other accepted query setting is `ssl` or `sslmode`. A deployment runs the migrations of the candidate release before it switches. Running `ALTER DEFAULT PRIVILEGES FOR ROLE <migration role> IN SCHEMA public GRANT INSERT ON TABLES TO <runtime role>` beforehand grants the log tables as they are created.

### First installation or upgrade from an unmanaged release

The warehouse starts only on a database that holds a source snapshot, and `warehouse-init` creates it with the service stopped.

1. Start with a clean release root and no `current` or `previous` links. The controller refuses links to installations without a managed digest, so do not create a digest marker for other code. Keep any earlier executable, service file and settings separately. Give the warehouse a database path of its own: a database of the prototype is refused (exit 78).
2. Install the verified candidate without switching to it. The command prints the installation, `/srv/warehouse/INSTALLED` below.

   ```sh
   python3 deploy/release.py install-test /path/to/bundle --test-root /srv/warehouse --digest DIGEST
   ```

3. Build the source snapshot and the first release as the service account, with the settings of the service. With `WAREHOUSE_SOURCE=TPCH`, run the first command once; it downloads the extension into the state directory.

   ```sh
   sudo systemd-run --pipe --wait --uid=warehouse --gid=warehouse \
     -p EnvironmentFile=/etc/warehouse/runtime.env -p StateDirectory=warehouse -p UMask=0077 \
     --setenv=HOME=/var/lib/warehouse \
     /srv/warehouse/INSTALLED/bin/python -I -c 'import duckdb; duckdb.connect().execute("INSTALL tpch")'
   sudo systemd-run --pipe --wait --uid=warehouse --gid=warehouse \
     -p EnvironmentFile=/etc/warehouse/runtime.env -p StateDirectory=warehouse -p UMask=0077 \
     --setenv=HOME=/var/lib/warehouse \
     /srv/warehouse/INSTALLED/bin/python -I -m scripts.init
   ```

4. Deploy the first managed release as described below. If it fails, the controller stops the service, since there is no earlier release to restore. Automatic rollback is available once there is a working managed installation.

### Rotate signing keys

For a planned rotation, provision new independent current keys on the API and place the old keys in `JWT_PREVIOUS_SECRET` and `JWT_PREVIOUS_REFRESH_SECRET`. Roll out verification support before the external issuer starts signing with the new keys. Check issuer, audience, user type, squads and expiry with real staging tokens. Remove the old verification keys as soon as the agreed token lifetime has elapsed and verify rejection. For an emergency revocation, remove the compromised key immediately and require reauthentication. Changing these variables requires restarting `warehouse.service`.

## Build, promote and roll back

The [release workflow](../.github/workflows/release.yml) is manual and restricted to main. Create protected GitHub environments named staging and production with required production reviewers. Use dedicated trusted self-hosted Linux runners labeled `warehouse-staging` and `warehouse-production` on the corresponding hosts. Restrict those runners to reviewed deployment workflows. Keep pull request checks on hosted runners.

- **staging** builds one candidate wheel with pinned build tooling and locked requirements. Both Python jobs install that wheel and check the build manifest against its SHA-256 digest. Only a passing bundle reaches the staging host.
- **promote** runs staging first and sends the same artifact to the production job after staging passes. Approve the environment only after checking smoke results, recovery and alert status.
- **rollback-staging** and **rollback-production** check the host's configured stage, then return to the previous installation. The warehouse database and the access logs stay as they are. Keep the previous environment settings available separately for configuration rollback.

The workflow verifies the expected manifest digest and checks the runtime settings, runs the PostgreSQL migrations when `DATABASE_URL` is set, and boots the candidate without its warehouse as a preflight. Then it swaps the `current` symlink and restarts the service. It checks the running stage and digest on loopback and through the configured ingress, and confirms that the unit is active. Only a `/ready` request authenticated with the metrics bearer token receives the `X-Warehouse-Stage` and `X-Warehouse-Release` headers. `warehouse-api` applies the same production policy in an installed release, and anywhere `WAREHOUSE_ENV=production`; managed release verification requires the installed digest marker. A failed restart, readiness check or staging smoke test restores the previous release. For an initial installation with no prior version, failure stops the service. A restart briefly interrupts traffic. If a deployment process is killed mid-switch, inspect both links and the service status before resuming.

### Activation window

The coordinator is ready once it serves a release of the warehouse. A start with a release present is ready quickly; a start that upgrades the catalog can take longer. The running check waits for readiness for the activation window, 60 seconds by default, and on staging the smoke run gets the same window. Extend it with `--activation-seconds` or the workflow's `activation_seconds` input, for instance when a smoke run rebuilds every product at a large scale. The workflow's deployment jobs allow 45 minutes in all.

### Roll back

A rollback stops `warehouse.service` and lets the previous build check, as `warehouse-check@<installation>.service`, that it can open the warehouse catalog (`scripts.init --check`). Only then does it switch and restart. When the check fails, the current release is started again and the rollback stops; `journalctl -u warehouse-check@<installation>.service` says why. A rollback that is interrupted or cancelled during the check stops the check and starts the current release again. The automatic rollback of a failed deployment makes the same check, and keeps the new release when the previous one cannot open the catalog. In that case stop `warehouse.service`, restore the backup taken before the upgrade and run the rollback again. Before a release that upgrades the catalog, start a backup with `POST /api/v1/admin/maintenance/create` and kind `BACKUP`, and wait until the run succeeds.

To validate a bundle without touching any service, start in the release checkout with a new temporary directory.

```sh
scratch=$(mktemp -d)
bash deploy/build.sh "$scratch/bundle"
python3 deploy/release.py install-test "$scratch/bundle" --test-root "$scratch/releases"
```

For a non-GitHub deployment, transfer the verified bundle and matching deployment script over a trusted channel. Obtain the independently retained SHA-256 of `SHA256SUMS` from the approved build. Run `python3 deploy/release.py staging /path/to/bundle --digest DIGEST`, then run the corresponding `production` command on the production host with the same digest. Run `python3 deploy/release.py rollback --stage staging` or `python3 deploy/release.py rollback --stage production` to restore the last working installation. Keep a single deployment in progress per environment. Archive old releases according to the host's retention policy.

## Exercise staging

Give only the staging release operator access to `/etc/warehouse/smoke.env`, which holds `STAGING_ADMIN_TOKEN`, an access token of an administrator. The smoke check reads it after verifying that the ingress runs the deployed stage and digest; `STAGING_BASE_URL`, if retained, must match `WAREHOUSE_INGRESS_URL`. Access tokens expire after an hour by default, so write a fresh one before each staging deployment, from the configured issuer or with `warehouse-token` (`bin/python -I -m scripts.token --help`).

```sh
cd /srv/warehouse/current
bin/python -I -m scripts.verify_release smoke --env-file /etc/warehouse/runtime.env --staging-file /etc/warehouse/smoke.env
```

The smoke check confirms that reading a release and starting a run are refused without a token, reads the active release, then starts one unforced run and waits for it to end. That run builds only products whose definitions or inputs changed, so it may publish a new release. Set throughput and latency targets for the deployment; the local test results do not establish them.

## Retention and recovery

With PostgreSQL, install [warehouse-prune.service](../deploy/warehouse-prune.service) and [its timer](../deploy/warehouse-prune.timer) with `/etc/warehouse/prune.env`, which holds a `DATABASE_URL` for a role that has only SELECT and DELETE on `public.transaction_log`. It deletes transaction summaries older than 90 days in small batches; edit `--days` in the unit to change the period. Staff access rows are kept unless you add `--staff-days` and grant that role the same rights on `public.staff_access_log`. Enable the timer after testing the service.

The coordinator backs the warehouse database up daily and keeps `WAREHOUSE_BACKUP_KEEP` copies, three by default. Copy them off the host and run a periodic restore drill with measured recovery time and loss targets. The runbooks for restoring a backup and for failed runs are in [warehouse.md](warehouse.md).

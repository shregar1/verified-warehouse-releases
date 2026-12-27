# Monitor the warehouse

1. Give the coordinator a dedicated `METRICS_TOKEN` of at least 32 non-whitespace ASCII characters. Use a separate secret from the JWT keys. With this option enabled, `GET /metrics` requires `Authorization: Bearer <token>` and rejects other credentials with 401.
2. Mount the raw token read-only at `/run/secrets/warehouse_metrics_token` in Prometheus. Copy the [scrape job](../deploy/monitoring/prometheus.yml) and [alert rules](../deploy/monitoring/warehouse.rules.yml), and replace the example host with the coordinator's private HTTPS endpoint. One coordinator owns a warehouse, so each warehouse has one target. Include any ASGI mount prefix in `metrics_path`.
3. Configure a separate checker to request `GET /ready` every 15 seconds with a timeout above three seconds. It answers 503 while the coordinator has no active release or does not serve its warehouse. Every completed check updates `warehouse_readiness_last_check_timestamp_seconds`, including a 503. It starts at zero. An absent or over-90-second-old heartbeat for one minute triggers an alert. Any caller can advance this timestamp, so also monitor the external checker's own availability. Keep `GET /health` for liveness.
4. With PostgreSQL, set up the prune timer target below. Run `promtool check config prometheus.yml` in the Prometheus configuration directory, reload the configuration, and confirm `up{job="warehouse-api"}` is 1. Route the `critical` and `warning` severity labels through Alertmanager.
5. Import the [Grafana dashboard](../deploy/monitoring/warehouse-dashboard.json) and select your Prometheus data source. Keep the job name `warehouse-api` or update its selectors in both files. The pool panel requires PostgreSQL.

## Monitor the prune timer

The [log retention](../deploy/warehouse-prune.service) unit publishes the last completion time and success flag from systemd's `SERVICE_RESULT` after each run. It writes an atomically replaced `.prom` file under its own `StateDirectory`, with only numeric samples and a fixed job name.

1. On the host running the timer, configure Node Exporter's textfile collector with `--collector.textfile.directory=/var/lib/node_exporter/textfile_collector`. Make this link in that directory and grant the collector read access.

   ```sh
   ln -s /var/lib/warehouse-metrics/prune/warehouse_prune.prom warehouse_prune.prom
   ```

2. Replace the `warehouse-jobs` scrape target with the private, TLS-protected exporter endpoint. Verify the job has completed at least once and `warehouse_timer_success{job="warehouse-jobs"}` reports 1. If you use another scheduler, publish the same two gauges. Without PostgreSQL there is no timer: remove the `warehouse-jobs` scrape job and alert group together.
3. A failed job alerts immediately after scraping. A missing exporter or result file alerts after five minutes. A completion older than 26 hours alerts even if the last run succeeded. Inspect `journalctl -u warehouse-prune.service` and confirm the next run succeeds.

Run `promtool test rules warehouse.rules.test.yml` from `deploy/monitoring` to check the alert transitions.

## Respond to alerts

The run journal, `GET /api/v1/run/list` with an administrator's token, gives the kind, status and error code of every run. The runbooks for each error code are in [warehouse.md](warehouse.md).

- **No active release**: product reads answer 503 and readiness fails. Read `journalctl -u warehouse.service`. A production start without a source snapshot exits 78 and names `warehouse-init`.
- **Run failing**: a release run or a maintenance run failed. The active release is unchanged. Look up its error code in the journal.
- **Run stuck**: a run has been in progress for over 75 minutes and no release run ended in that time. A run should end within `WAREHOUSE_RUN_TIMEOUT_SECONDS`, one hour by default; if you raise that limit, raise the 75 minutes of the rule with it. Check the journal of the service, then restart `warehouse.service`. The run ends `FAILED` and the active release stays.
- **Publication rate high**: a replaced release is retired at the next prune, which runs before every build, so a client paging through one can get 404 `RELEASE_NOT_RETAINED` and has to start over. Find who publishes in the run journal.
- **Prune overdue**: replaced artifact tables keep their disk space. Check the `PRUNE` runs; an administrator can start one with `POST /api/v1/admin/maintenance/create` and kind `PRUNE`.
- **Backup overdue**: check the `BACKUP` runs and the space in the backup directory, then start one with kind `BACKUP`. A MotherDuck database is not backed up by the coordinator.
- **Integrity failed**: a published artifact no longer matches its evidence. Readiness is not affected. Read the run before any rollback, and follow the restore runbook.
- **Disk low**: the volume holds less than twice the database, or less than 1 GiB. Builds and backups need the room. Free space or grow the volume of `/var/lib/warehouse`.
- **Restart loop**: read `journalctl -u warehouse.service`. Exit 70 means a commit failed or the database engine invalidated itself. Exit 75 means the database cannot be owned now: another process holds its lock or lease, or this one was fenced off. systemd restarts after both, but not after 78, a setting, source or catalog error. After five starts in five minutes the unit stays failed. Fix the cause, then run `systemctl reset-failed warehouse.service` and `systemctl start warehouse.service`.
- **Stale blacklist**: restore MongoDB reads. Verify `warehouse_blacklist_ready` returns to 1 and the snapshot age drops below `BLACKLIST_MAX_STALE_SECONDS`.
- **Staff audit write failed**: requests that need an audit row are refused until the rows commit. Check PostgreSQL and the runtime role's INSERT on `public.staff_access_log`.
- **Transaction log dropped**: summaries were lost to a full queue, a database error or a shutdown timeout. Check PostgreSQL and pool saturation. The stderr line for each request still exists for the gap.
- **Redis fallback**: the coordinator enforces quotas on its own during the outage. Restore Redis and verify the fallback counter stops increasing under traffic.

Tune thresholds against normal traffic. The error alert requires over 5% server errors and at least 100 HTTP requests in a rolling five-minute window for three minutes. HTTP totals include probes. Counter increases are estimates and can miss events before the first scrape, so retain application logs for incident review.

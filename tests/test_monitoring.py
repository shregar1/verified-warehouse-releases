import asyncio
import json
import re
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
import yaml

from application import create_app
from configurations.runtime import Settings
from constants.warehouse import RunKind
from scripts import timer_metrics

MONITORING = Path(__file__).resolve().parents[1] / "deploy" / "monitoring"
# What a coordinator with a warehouse exports besides the counters (design section 8).
WAREHOUSE_GAUGES = frozenset(
    f"warehouse_{name}"
    for name in (
        "active_release_sequence",
        "active_release_age_seconds",
        "gate_state",
        "run_in_progress",
        "database_bytes",
        "wal_bytes",
        "disk_free_bytes",
        "artifact_tables",
        "pins",
        "last_success_timestamp_seconds",
    )
)


@pytest.mark.asyncio
async def test_only_completed_readiness_checks_advance_heartbeat(tmp_path, monkeypatch):
    now = 100
    monkeypatch.setattr("controllers.health.routes.time", lambda: now)
    token = "m" * 40
    settings = Settings(local_directory=tmp_path, metrics_token=token)
    app = create_app(settings)
    log_store = AsyncMock(side_effect=[False, True])
    monkeypatch.setattr(app.state.logs, "ready", log_store)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):

        async def heartbeat():
            result = await client.get("/metrics", headers={"Authorization": f"Bearer {token}"})
            assert result.status_code == 200
            metric = "warehouse_readiness_last_check_timestamp_seconds "
            return int(
                next(
                    line.removeprefix(metric) for line in result.text.splitlines() if line.startswith(metric)
                )
            )

        assert (await client.get("/health")).status_code == 200
        assert await heartbeat() == 0
        assert (await client.get("/ready")).status_code == 503
        assert await heartbeat() == 100
        now = 120
        assert (await client.get("/ready")).status_code == 200
        assert await heartbeat() == 120
        now = 140
        entered = asyncio.Event()

        async def blocked():
            entered.set()
            await asyncio.Event().wait()

        log_store.side_effect = blocked
        probe = asyncio.create_task(client.get("/ready"))
        await asyncio.wait_for(entered.wait(), 1)
        probe.cancel()
        with pytest.raises(asyncio.CancelledError):
            await probe
        assert await heartbeat() == 120


@pytest.mark.parametrize("timer", ["prune"])
def test_timer_service_reports_outcome_and_recovers(tmp_path, monkeypatch, timer):
    service = Path(__file__).resolve().parents[1] / "deploy" / f"warehouse-{timer}.service"
    config = service.read_text()
    assert f"StateDirectory=warehouse-metrics/{timer}\n" in config
    assert f"ExecStopPost=/srv/warehouse/current/bin/python -I -m scripts.timer_metrics {timer}\n" in config
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path))
    monkeypatch.setattr("sys.argv", ["timer_metrics", timer])
    monkeypatch.setattr(timer_metrics, "time", lambda: now)
    path = tmp_path / f"warehouse_{timer}.prom"
    for now, result, success in [
        (100, "success", 1),
        (110, "exit-code", 0),
        (120, "timeout", 0),
        (130, "success", 1),
    ]:
        monkeypatch.setenv("SERVICE_RESULT", result)
        timer_metrics.main()
        assert list(tmp_path.iterdir()) == [path]
        assert path.stat().st_mode & 0o777 == 0o644
        samples = [line for line in path.read_text().splitlines() if not line.startswith("#")]
        assert samples == [
            f'warehouse_timer_last_completion_timestamp_seconds{{timer="{timer}"}} {now}',
            f'warehouse_timer_success{{timer="{timer}"}} {success}',
        ]


def test_a_timer_that_no_longer_exists_is_refused(tmp_path):
    for timer in ("backup", "reconcile"):
        with pytest.raises(ValueError, match="Unknown timer"):
            timer_metrics.publish(tmp_path, timer, "success")
    assert not list(tmp_path.iterdir())


def test_failed_timer_metric_publication_preserves_previous_snapshot(tmp_path, monkeypatch):
    timer_metrics.publish(tmp_path, "prune", "success")
    path = tmp_path / "warehouse_prune.prom"
    previous = path.read_bytes()

    def fail_replace(*args):
        raise OSError("unavailable")

    monkeypatch.setattr(Path, "replace", fail_replace)
    with pytest.raises(OSError, match="unavailable"):
        timer_metrics.publish(tmp_path, "prune", "timeout")
    assert list(tmp_path.iterdir()) == [path]
    assert path.read_bytes() == previous


def rules() -> dict[str, dict]:
    groups = yaml.safe_load((MONITORING / "warehouse.rules.yml").read_text())["groups"]
    return {rule["alert"]: rule | {"group": group["name"]} for group in groups for rule in group["rules"]}


def rule_tests() -> list[dict]:
    return yaml.safe_load((MONITORING / "warehouse.rules.test.yml").read_text())["tests"]


def test_every_coordinator_alert_has_a_rule_test_that_fires_and_one_that_does_not():
    alerts = {name for name, rule in rules().items() if rule["group"] == "warehouse-coordinator"}
    assert alerts == {
        "WarehouseNoActiveRelease",
        "WarehouseRunFailing",
        "WarehouseRunStuck",
        "WarehousePublicationRateHigh",
        "WarehousePruneOverdue",
        "WarehouseBackupOverdue",
        "WarehouseIntegrityFailed",
        "WarehouseDiskLow",
        "WarehouseRestartLoop",
    }
    cases = [case for test in rule_tests() for case in test["alert_rule_test"]]
    for name in alerts:
        outcomes = {bool(case["exp_alerts"]) for case in cases if case["alertname"] == name}
        assert outcomes == {True, False}, name


def rendered(text: str, labels: dict[str, str]) -> str:
    """An annotation of a rule as an alert with these labels would show it."""
    return re.sub(r"{{ \$labels\.(\w+) }}", lambda match: labels[match[1]], text)


def test_rule_tests_expect_what_their_rules_say():
    # promtool runs in CI only, so the labels and texts it would compare are checked here as well.
    known = rules()
    for case in (case for test in rule_tests() for case in test["alert_rule_test"]):
        rule = known[case["alertname"]]
        for alert in case["exp_alerts"]:
            labels = alert["exp_labels"]
            assert labels["severity"] == rule["labels"]["severity"], case["alertname"]
            assert alert["exp_annotations"] == {
                key: rendered(text, labels) for key, text in rule["annotations"].items()
            }, case["alertname"]


def test_a_stuck_run_is_told_by_the_release_runs_that_ended_not_by_those_admitted():
    # Maintenance runs have a slot of their own: they are admitted beside a release run that is stuck.
    counted = re.findall(r"warehouse_runs_(\w+)_total", rules()["WarehouseRunStuck"]["expr"])
    assert sorted(counted) == ["failed", "published", "unchanged"]


@pytest.mark.asyncio
async def test_alerts_and_dashboard_read_only_metrics_that_exist(tmp_path):
    token = "m" * 40
    app = create_app(Settings(local_directory=tmp_path, metrics_token=token))
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client,
    ):
        response = await client.get("/metrics", headers={"Authorization": f"Bearer {token}"})
    timer_metrics.publish(tmp_path, "prune", "success")
    samples = response.text + (tmp_path / "warehouse_prune.prom").read_text()
    exported = {re.split(r"[{ ]", line)[0] for line in samples.splitlines() if not line.startswith("#")}
    exported |= WAREHOUSE_GAUGES
    # Only with PostgreSQL, which this application has not got.
    exported |= {"warehouse_postgres_connections_in_use", "warehouse_postgres_connection_limit"}

    dashboard = json.loads((MONITORING / "warehouse-dashboard.json").read_text())
    shown = [target["expr"] for panel in dashboard["panels"] for target in panel["targets"]]
    alerting = [rule["expr"] for rule in rules().values()]
    series = [item["series"] for test in rule_tests() for item in test["input_series"]]
    for expression in shown + alerting + series:
        assert set(re.findall(r"\bwarehouse_[a-z0-9_]+", expression)) <= exported, expression
    kinds = {kind for text in shown + alerting + series for kind in re.findall(r'kind="(\w+)"', text)}
    assert kinds == {RunKind.PRUNE, RunKind.BACKUP}
    assert WAREHOUSE_GAUGES <= set(re.findall(r"\bwarehouse_[a-z0-9_]+", " ".join(shown)))


def test_prometheus_scrapes_the_one_coordinator():
    config = yaml.safe_load((MONITORING / "prometheus.yml").read_text())
    (job,) = [job for job in config["scrape_configs"] if job["job_name"] == "warehouse-api"]
    assert [len(static["targets"]) for static in job["static_configs"]] == [1]

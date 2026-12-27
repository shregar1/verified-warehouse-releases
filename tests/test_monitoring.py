import asyncio
from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest

from application import create_app
from configurations.runtime import Settings
from scripts import timer_metrics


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

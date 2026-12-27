import os
import re
import subprocess
import sys
from dataclasses import replace
from hashlib import sha256
from importlib import import_module
from importlib.util import find_spec
from pathlib import Path
from unittest.mock import AsyncMock, Mock

import httpx
import pytest

import production
from application import create_app
from configurations.runtime import Settings
from constants.api.definition import APIDefinition
from deploy import release
from production import production_settings
from scripts import verify_release
from scripts.verify_release import staging_url


def candidate(root: Path, name: str):
    destination = root / name
    (destination / "bin").mkdir(parents=True)
    (destination / "bin/python").touch()
    (destination / "warehouse-release.sha256").write_text("a" * 64)
    return destination


@pytest.fixture
def staging_host(tmp_path, monkeypatch):
    monkeypatch.setattr(release, "CONFIG", tmp_path)
    (tmp_path / "runtime.env").write_text("WAREHOUSE_STAGE=staging\n")


@pytest.mark.parametrize("stage", ["restart", "smoke", "success"])
def test_activation_failure_restores_last_release(tmp_path, monkeypatch, stage, staging_host):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(old)
    events = []

    def restart(installed, target_stage):
        assert installed == current.resolve() and target_stage == "staging"
        events.append(current.resolve())
        if stage == "restart" and current.resolve() == new:
            raise RuntimeError("unavailable")

    def smoke():
        if stage == "smoke":
            raise RuntimeError("bad release")

    monkeypatch.setattr(release, "verify", Mock())
    monkeypatch.setattr(release, "restart", restart)
    if stage == "success":
        release.activate(tmp_path, new, "staging", smoke)
        assert current.resolve() == new and (tmp_path / "previous").resolve() == old
        release.activate(tmp_path, (tmp_path / "previous").resolve(), "staging", lambda: None)
    else:
        with pytest.raises(RuntimeError):
            release.activate(tmp_path, new, "staging", smoke)
    assert events == [new, old]
    assert current.resolve() == old


def test_checksum_mismatch_never_installs(tmp_path, monkeypatch):
    installer = Mock()
    monkeypatch.setattr(release, "run", installer)
    for file in [
        "verified_warehouse-0.1-py3-none-any.whl",
        "SHA256SUMS",
        "requirements.txt",
        "requirements-mcp.txt",
    ]:
        (tmp_path / file).write_text("wrong")
    with pytest.raises(ValueError, match="checksum"):
        release.install(tmp_path, tmp_path)
    installer.assert_not_called()


def test_production_preflight_requires_explicit_settings(monkeypatch):
    for name in ("DATABASE_URL", "REDIS_URL", "RATE_LIMIT_REDIS_URL"):
        monkeypatch.delenv(name, raising=False)
    # A development build is refused even with everything else a release needs.
    for key, value in {
        "WAREHOUSE_ENV": "development",
        "METRICS_TOKEN": "c" * 40,
        "WAREHOUSE_STAGE": "production",
    }.items():
        monkeypatch.setenv(key, value)
    with pytest.raises(RuntimeError, match="WAREHOUSE_ENV"):
        production_settings()
    for key, value in {
        "WAREHOUSE_ENV": "production",
        "JWT_SECRET": "a" * 40,
        "JWT_REFRESH_SECRET": "b" * 40,
        "WAREHOUSE_DATABASE": "/var/lib/warehouse/warehouse.duckdb",
        "WAREHOUSE_MEMORY_LIMIT": "8GB",
        "WAREHOUSE_LOCAL_DIR": "/var/lib/warehouse",
    }.items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("WAREHOUSE_STAGE")
    with pytest.raises(RuntimeError, match="WAREHOUSE_STAGE"):
        production_settings()
    monkeypatch.setenv("WAREHOUSE_STAGE", "production")
    # Neither PostgreSQL nor a shared Redis is required.
    settings = production_settings()
    assert (settings.database_url, settings.rate_limit_url) == ("", "")
    # Without PostgreSQL the access logs need a directory that does not move with the release.
    monkeypatch.delenv("WAREHOUSE_LOCAL_DIR")
    with pytest.raises(ValueError, match="WAREHOUSE_LOCAL_DIR"):
        production_settings()
    # A database URL that is set is pinned to one port.
    monkeypatch.setenv("DATABASE_URL", "postgresql://database.example.test/warehouse")
    assert production_settings().database_url == "postgresql://database.example.test:5432/warehouse"
    monkeypatch.delenv("METRICS_TOKEN")
    with pytest.raises(RuntimeError, match="METRICS_TOKEN"):
        production_settings()


def test_staging_checks_refuse_live_host_or_plaintext(monkeypatch):
    monkeypatch.setenv("WAREHOUSE_STAGE", "production")
    with pytest.raises(RuntimeError, match="staging"):
        staging_url()
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "http://staging.example.test")
    with pytest.raises(RuntimeError, match="HTTPS"):
        staging_url()
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://staging.example.test/prefix/")
    monkeypatch.delenv("STAGING_BASE_URL", raising=False)
    assert staging_url() == "https://staging.example.test/prefix"
    monkeypatch.setenv("STAGING_BASE_URL", "https://wrong.example.test/prefix")
    with pytest.raises(RuntimeError, match="match"):
        staging_url()


def test_release_rejects_self_consistent_bundle_with_wrong_external_digest(tmp_path, monkeypatch):
    installer = Mock()
    monkeypatch.setattr(release, "run", installer)
    files = ["verified_warehouse-0.1-py3-none-any.whl", "requirements.txt", "requirements-mcp.txt"]
    for file in files:
        (tmp_path / file).write_bytes(b"example")
    manifest = "".join(f"{sha256(b'example').hexdigest()}  {name}\n" for name in files)
    (tmp_path / "SHA256SUMS").write_text(manifest)
    with pytest.raises(ValueError, match="checksum"):
        release.install(tmp_path, tmp_path, "0" * 64)
    installer.assert_not_called()


def test_rollback_refuses_stage_mismatch_before_switch(tmp_path, monkeypatch, staging_host):
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(new)
    verify = Mock()
    monkeypatch.setattr(release, "verify", verify)
    restart = Mock()
    monkeypatch.setattr(release, "restart", restart)
    with pytest.raises(ValueError, match="Host stage"):
        release.activate(tmp_path, old, "production", lambda: None)
    verify.assert_not_called()
    (old / "warehouse-release.sha256").unlink()
    with pytest.raises(ValueError, match="managed"):
        release.activate(tmp_path, old, "staging", lambda: None)
    verify.assert_not_called()
    restart.assert_not_called()
    assert current.resolve() == new


def test_bundle_without_the_mcp_requirements_never_installs(tmp_path, monkeypatch):
    installer = Mock()
    monkeypatch.setattr(release, "run", installer)
    files = ["verified_warehouse-0.1-py3-none-any.whl", "requirements.txt"]
    for file in files:
        (tmp_path / file).write_bytes(b"example")
    (tmp_path / "SHA256SUMS").write_text(
        "".join(f"{sha256(b'example').hexdigest()}  {name}\n" for name in files)
    )
    with pytest.raises(ValueError, match="checksum"):
        release.install(tmp_path, tmp_path)
    installer.assert_not_called()


@pytest.mark.parametrize("healthy", [True, False])
def test_mcp_activation_checks_stage_and_restores_last_release(tmp_path, monkeypatch, healthy):
    monkeypatch.setattr(release, "CONFIG", tmp_path)
    (tmp_path / "mcp.env").write_text("WAREHOUSE_STAGE=staging\nMCP_PORT=8123\n")
    assert release.mcp_health_url() == "http://127.0.0.1:8123/health"
    old = candidate(tmp_path, "old")
    new = candidate(tmp_path, "new")
    current = tmp_path / "current"
    current.symlink_to(old)
    started = []

    def start(installed):
        assert installed == current.resolve()
        started.append(installed)
        if not healthy and installed == new:
            raise RuntimeError("MCP worker failed its health check")

    monkeypatch.setattr(release, "restart_mcp", start)
    with pytest.raises(ValueError, match="Host stage"):
        release.activate_mcp(tmp_path, new, "production")
    assert started == [] and current.resolve() == old
    if healthy:
        release.activate_mcp(tmp_path, new, "staging")
        assert started == [new]
        assert current.resolve() == new and (tmp_path / "previous").resolve() == old
    else:
        with pytest.raises(RuntimeError, match="health"):
            release.activate_mcp(tmp_path, new, "staging")
        assert started == [new, old] and current.resolve() == old


@pytest.mark.asyncio
@pytest.mark.parametrize("quota_store", ["", "redis://quotas.example.test/0"], ids=["local", "shared"])
async def test_preflight_boots_the_release_and_checks_only_a_configured_quota_store(
    monkeypatch, tmp_path, quota_store
):
    settings = Settings(
        environment="production",
        jwt_secret="a" * 48,
        refresh_secret="b" * 48,
        metrics_token="m" * 48,
        local_directory=tmp_path,
        warehouse_database=str(tmp_path / "warehouse.duckdb"),
        warehouse_memory_limit="1GB",
        rate_limit_url=quota_store,
    )
    quotas = AsyncMock()
    monkeypatch.setattr("scripts.check_quotas.verify_quotas", quotas)
    await verify_release.preflight(settings)
    assert quotas.await_count == bool(quota_store)
    # Development serves the API schema, which a release must not.
    with pytest.raises(RuntimeError, match="schema"):
        await verify_release.preflight(replace(settings, environment="development"))

    def unready(value):
        app = create_app(value)
        app.state.logs.ready = AsyncMock(return_value=False)
        return app

    monkeypatch.setattr(verify_release, "create_app", unready)
    with pytest.raises(RuntimeError, match="Expected 200, received 503"):
        await verify_release.preflight(settings)
    assert quotas.await_count == bool(quota_store)


def test_service_unit_starts_the_production_factory():
    unit = (Path(__file__).resolve().parents[1] / "deploy" / "warehouse.service").read_text()
    (target,) = re.findall(r"^ExecStart=.* --factory (\S+) ", unit, re.MULTILINE)
    module, name = target.split(":")
    assert getattr(import_module(module), name) is production.production_app


def test_mcp_service_runs_the_managed_release():
    unit = (Path(__file__).resolve().parents[1] / "deploy" / "warehouse-mcp.service").read_text()
    assert "ExecStart=/srv/warehouse-mcp/current/bin/python -I -m mcp_server\n" in unit
    assert "EnvironmentFile=/etc/warehouse/mcp.env\n" in unit and "User=warehouse-mcp\n" in unit


def test_running_service_must_be_active_after_check(tmp_path, monkeypatch):
    run = Mock()
    verify = Mock()
    monkeypatch.setattr(release, "run", run)
    monkeypatch.setattr(release, "verify", verify)
    release.restart(tmp_path, "production")
    verify.assert_called_once_with(tmp_path, "production", "running")
    assert run.call_args.args == ("systemctl", "is-active", "--quiet", "warehouse.service")


@pytest.mark.asyncio
async def test_ready_exposes_boot_identity_only_to_authorized_checks(monkeypatch, tmp_path):
    settings = Settings(metrics_token="m" * 40, local_directory=tmp_path)
    monkeypatch.setattr(production, "production_settings", lambda: settings)
    monkeypatch.setattr(production, "installed_digest", lambda: "a" * 64)
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "a" * 64)
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    app = production.production_app()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://localhost") as client,
    ):
        for token in ("", "wrong"):
            response = await client.get("/ready", headers=verify_release.bearer(token))
            assert response.status_code == 200
            assert (
                "x-warehouse-stage" not in response.headers and "x-warehouse-release" not in response.headers
            )
        await verify_release.verify_identity(client, settings)
        monkeypatch.setenv("WAREHOUSE_STAGE", "production")
        with pytest.raises(RuntimeError, match="digest"):
            await verify_release.verify_identity(client, settings)
        monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
        monkeypatch.setattr(verify_release, "installed_digest", lambda: "b" * 64)
        with pytest.raises(RuntimeError, match="digest"):
            await verify_release.verify_identity(client, settings)


@pytest.mark.asyncio
async def test_missing_identity_stops_staging_before_credentials_or_writes(monkeypatch, tmp_path):
    settings = Settings(metrics_token="m" * 40, local_directory=tmp_path)
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://ingress.example.test/app")
    monkeypatch.delenv("STAGING_BASE_URL", raising=False)
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "a" * 64)
    requests = []

    def handler(request):
        requests.append(request)
        return httpx.Response(200, json={"status": "ready"})

    client = httpx.AsyncClient
    monkeypatch.setattr(
        verify_release.httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )
    with pytest.raises(RuntimeError, match="digest"):
        await verify_release.staging(settings)
    assert [(r.method, r.url.path) for r in requests] == [("GET", "/app/ready")]
    assert requests[0].headers["authorization"] == f"Bearer {settings.metrics_token}"


@pytest.mark.asyncio
@pytest.mark.parametrize("anonymous_read", [401, 200], ids=["refused", "open"])
async def test_staging_smoke_requires_sign_in_for_the_release(monkeypatch, tmp_path, anonymous_read):
    settings = Settings(metrics_token="m" * 40, local_directory=tmp_path)
    monkeypatch.setenv("WAREHOUSE_STAGE", "staging")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://ingress.example.test/app")
    monkeypatch.delenv("STAGING_BASE_URL", raising=False)
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "a" * 64)
    requests = []

    def handler(request):
        requests.append((request.method, request.url.path, request.headers.get("authorization")))
        if request.url.path == "/app/ready":
            return httpx.Response(
                200, headers={"X-Warehouse-Stage": "staging", "X-Warehouse-Release": "a" * 64}
            )
        return httpx.Response(200 if request.url.path == "/app/health" else anonymous_read)

    client = httpx.AsyncClient
    monkeypatch.setattr(
        verify_release.httpx,
        "AsyncClient",
        lambda **kwargs: client(transport=httpx.MockTransport(handler), **kwargs),
    )
    if anonymous_read == 401:
        await verify_release.staging(settings)
    else:
        with pytest.raises(RuntimeError, match="Expected 401, received 200"):
            await verify_release.staging(settings)
    # Only the identity check carries a credential.
    assert requests == [
        ("GET", "/app/ready", f"Bearer {settings.metrics_token}"),
        ("GET", "/app/health", None),
        ("GET", f"/app{APIDefinition.RELEASE_FETCH.url}", None),
    ]


@pytest.mark.asyncio
async def test_running_checks_loopback_and_prefixed_ingress_without_proxy_or_redirects(monkeypatch):
    requests = []
    settings = Settings(metrics_token="m" * 40)
    monkeypatch.setenv("WAREHOUSE_STAGE", "production")
    monkeypatch.setenv("WAREHOUSE_INGRESS_URL", "https://ingress.example.test/api")
    monkeypatch.setattr(verify_release, "installed_digest", lambda: "d" * 64)

    def handler(request):
        requests.append(str(request.url))
        return httpx.Response(
            200,
            headers={"X-Warehouse-Stage": "production", "X-Warehouse-Release": "d" * 64},
        )

    client = httpx.AsyncClient

    def local_client(**kwargs):
        assert kwargs["trust_env"] is False and kwargs["follow_redirects"] is False
        return client(transport=httpx.MockTransport(handler), **kwargs)

    monkeypatch.setattr(verify_release.httpx, "AsyncClient", local_client)
    await verify_release.running(settings)
    assert requests == ["http://127.0.0.1:8000/ready", "https://ingress.example.test/api/ready"]


# Runs one entry module as a program, with no server, then reports which .env files it loaded.
PROBE = """
import os, runpy, sys
import uvicorn

uvicorn.run = uvicorn.Server.run = lambda *args, **kwargs: None
sys.argv = sys.argv[1:]
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
except (Exception, SystemExit):
    pass  # Each one stops for want of a database, which this test does not give it.
print("loaded:", os.environ.get("FROM_PARENT", "-"), os.environ.get("FROM_CURRENT", "-"))
"""


@pytest.mark.parametrize("current", [True, False], ids=["own-env-file", "no-env-file"])
@pytest.mark.parametrize(
    "entry", ["main", "migrations.__main__", "scripts.prune_logs", "scripts.provision_blacklist"]
)
def test_entry_points_never_load_a_parent_directory_env_file(tmp_path, entry, current):
    root = Path(__file__).resolve().parents[1]
    # A copy, so that a search starting beside the file would find the planted parent file. It is copied
    # from the importable module: CI also runs the tests against the installed wheel, with no sources
    # beside them.
    program = tmp_path / "project" / "entry.py"
    working = program.parent / "work"
    working.mkdir(parents=True)
    program.write_text(Path(find_spec(entry).origin).read_text())
    (program.parent / "probe.py").write_text(PROBE)
    (tmp_path / ".env").write_text("FROM_PARENT=parent\n")
    if current:
        (working / ".env").write_text("FROM_CURRENT=current\n")

    result = subprocess.run(
        [sys.executable, str(program.parent / "probe.py"), str(program)],
        cwd=working,
        env={"HOME": str(tmp_path), "PATH": os.defpath, "PYTHONPATH": str(root)},
        capture_output=True,
        text=True,
        timeout=60,
        check=True,
    )
    assert result.stdout.splitlines()[-1] == f"loaded: - {'current' if current else '-'}"

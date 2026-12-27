import asyncio
import os
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import uuid4

import brotli
import httpx
import pytest
from dotenv import dotenv_values
from fastapi import Request
from starlette.responses import PlainTextResponse, StreamingResponse

from application import create_app
from configurations.runtime import Settings
from constants.api.agent_access import APIAgentAccess
from constants.api.definition import APIDefinition
from dtos.middleware.rate_limit import RateLimitDTO
from middlewares.auth.jwt import JWTAuthenticationMiddleware
from models.blacklist import Blacklist
from repositories.blacklist import BlacklistRepository
from utilities.document.scanner import DocumentScanner, ScanUnavailable
from utilities.security.blacklist import BlacklistUtility


def test_invalid_proxy_configuration_fails_before_accepting_traffic(monkeypatch):
    monkeypatch.setenv("TRUSTED_PROXY_CIDRS", "invalid")
    with pytest.raises(ValueError, match="invalid"):
        create_app(Settings())


def credentials(app, tenant="tenant-a"):
    token = app.state.jwt.create_access_token("user", user_type_code="ADMIN", tenant_urn=tenant)
    return {"authorization": f"Bearer {token}"}


@asynccontextmanager
async def running(app, root_path=""):
    @app.get("/identity")
    async def identity(request: Request):
        return {"tenant": request.state.tenant_urn}

    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app, root_path=root_path), base_url=f"http://test{root_path}/"
        ) as client,
    ):
        yield client


@pytest.mark.asyncio
async def test_blacklist_startup_snapshot_recovery_and_shutdown(tmp_path):
    repository = AsyncMock(spec=BlacklistRepository)
    repository.list.side_effect = [
        ConnectionError("startup outage"),
        [Blacklist(type="tenant", value="tenant-a")],
        ConnectionError("refresh outage"),
        [],
    ]
    app = create_app(Settings(local_directory=tmp_path), blacklist_repository=repository)
    policy = app.state.blacklist
    tenant = credentials(app)
    async with running(app) as client:
        poller = policy._task
        assert poller is not None and not poller.done()
        assert (await client.get("/health")).json() == {"status": "ok"}
        assert (await client.get("/ready")).status_code == 503
        assert (await client.get("/identity", headers=tenant)).status_code == 503

        await policy.refresh()
        snapshot = policy.loaded_at
        assert snapshot is not None
        assert (await client.get("/ready")).json() == {"status": "ready"}
        assert (await client.get("/identity", headers=tenant)).status_code == 403
        allowed = await client.get("/identity", headers=credentials(app, "tenant-b"))
        assert allowed.json() == {"tenant": "tenant-b"}

        await policy.refresh()
        assert policy.loaded_at == snapshot
        assert (await client.get("/ready")).status_code == 200
        assert (await client.get("/identity", headers=tenant)).status_code == 403

        await policy.refresh()
        assert (await client.get("/identity", headers=tenant)).json() == {"tenant": "tenant-a"}
        assert (await client.get("/identity")).status_code == 401

    assert poller.cancelled() and policy._task is None


@pytest.mark.asyncio
async def test_mounted_blacklist_expires_and_recovers_once_per_outage(tmp_path, monkeypatch):
    now = 100
    events = []
    monkeypatch.setattr("utilities.security.blacklist.monotonic", lambda: now)
    monkeypatch.setattr("utilities.security.blacklist.increment", events.append)
    repository = AsyncMock(spec=BlacklistRepository)
    repository.list.side_effect = [[], ConnectionError(), []]
    settings = Settings(local_directory=tmp_path, blacklist_max_stale_seconds=60)
    app = create_app(settings, blacklist_repository=repository)
    async with running(app, "/mounted") as client:
        headers = credentials(app)
        now += 59
        await app.state.blacklist.refresh()
        assert (await client.get("/identity", headers=headers)).status_code == 200
        assert (await client.get("/ready")).status_code == 200
        now += 1
        assert (await client.get("/health")).status_code == 200
        assert (await client.get("/ready")).status_code == 503
        assert (await client.get("/identity", headers=headers)).status_code == 503
        assert events == ["blacklist_refresh_failures", "blacklist_stale"]
        await app.state.blacklist.refresh()
        assert (await client.get("/ready")).status_code == 200
        assert (await client.get("/identity", headers=headers)).status_code == 200
        now += 60
        assert not app.state.blacklist.ready
        assert events.count("blacklist_stale") == 2


@pytest.mark.asyncio
async def test_blacklist_bounds_initial_and_refresh_reads_and_polls_again(monkeypatch):
    events = []
    monkeypatch.setattr("utilities.security.blacklist.increment", events.append)
    repository = AsyncMock(spec=BlacklistRepository)
    loaded = asyncio.Event()
    attempts = 0

    async def snapshot():
        nonlocal attempts
        attempts += 1
        if attempts in (1, 3):
            await asyncio.Event().wait()
        loaded.set()
        return [Blacklist(type="tenant", value="tenant-a")] if attempts == 2 else []

    repository.list.side_effect = snapshot
    policy = BlacklistUtility(refresh_seconds=0.01, read_timeout_seconds=0.02)
    try:
        await asyncio.wait_for(policy.start(repository), 1)
        assert not policy.ready
        await asyncio.wait_for(loaded.wait(), 1)
        assert policy.ready and policy.is_blocked("tenant", "tenant-a")
        loaded.clear()
        await asyncio.wait_for(loaded.wait(), 1)
        assert policy.ready and not policy.is_blocked("tenant", "tenant-a")
        assert events == ["blacklist_refresh_failures", "blacklist_refresh_failures"]
    finally:
        await policy.stop()


def test_short_blacklist_lifetime_leaves_time_for_snapshot_read(tmp_path):
    app = create_app(Settings(local_directory=tmp_path, blacklist_max_stale_seconds=10))
    policy = app.state.blacklist
    assert 0 < policy.refresh_seconds + policy.read_timeout_seconds < 10


@pytest.mark.asyncio
@pytest.mark.parametrize("stall", ["drain", "read", "close"])
async def test_scanner_deadline_includes_transport_close_and_recovers(tmp_path, monkeypatch, stall):
    blocked = asyncio.Event()
    scanner = DocumentScanner(tmp_path / "socket", timeout=0.02)
    writer = Mock(
        drain=AsyncMock(side_effect=blocked.wait if stall == "drain" else None),
        wait_closed=AsyncMock(side_effect=blocked.wait),
    )
    reader = AsyncMock()
    reader.readuntil.return_value = b"stream: OK\0"
    if stall == "read":

        async def stalled_read(*_):
            await blocked.wait()

        reader.readuntil.side_effect = stalled_read
    recovered = Mock(drain=AsyncMock(), wait_closed=AsyncMock())
    healthy = AsyncMock()
    healthy.readuntil.return_value = b"stream: OK\0"
    monkeypatch.setattr(
        asyncio, "open_unix_connection", AsyncMock(side_effect=[(reader, writer), (healthy, recovered)])
    )
    with pytest.raises(ScanUnavailable):
        await asyncio.wait_for(scanner.scan(b"test"), 1)
    writer.transport.abort.assert_called_once_with()
    await scanner.scan(b"test")
    recovered.wait_closed.assert_awaited_once()


@pytest.mark.asyncio
async def test_login_is_public_for_configured_path_and_method_only():
    protected = APIDefinition.DOCUMENT_UPLOAD
    login = protected.model_copy(update={"agent_access": APIAgentAccess.LOGIN})
    path = login.url.format(urn=uuid4())
    for apis, expected in [([], 401), ([protected], 401), ([login], 200), ([login, protected], 401)]:
        middleware = JWTAuthenticationMiddleware(PlainTextResponse("ok"), jwt_utility=Mock(), apis=apis)
        transport = httpx.ASGITransport(app=middleware, root_path="/mounted")
        async with httpx.AsyncClient(transport=transport, base_url="http://test/mounted/") as client:
            assert (await client.post(path)).status_code == expected
            assert (await client.get(path)).status_code == 401
            assert (await client.post("/other")).status_code == 401


@pytest.mark.asyncio
async def test_mounted_upload_concurrency_rejects_before_body_read_and_releases(tmp_path, monkeypatch):
    # Mounted upload rules override the generic file limit.
    monkeypatch.setenv("PAYLOAD_MAX_FILE_BYTES", "1")
    entered, release = asyncio.Event(), asyncio.Event()

    async def pause_upload(*args, **kwargs):
        entered.set()
        await release.wait()

    async def unread_body():
        pytest.fail("A rejected upload must not read the multipart body")
        yield b""

    storage = AsyncMock()
    storage.upload_bytes.side_effect = pause_upload
    app = create_app(Settings(local_directory=tmp_path, max_concurrent_uploads=1), storage=storage)
    headers = credentials(app)
    files = {"file": ("receipt.txt", b"abc", "text/plain")}
    path = APIDefinition.DOCUMENT_UPLOAD.url
    async with running(app, "/mounted") as client:

        async def forbidden():
            token = app.state.jwt.create_access_token("user", user_type_code="USER")
            response = await client.post(
                path.format(urn=uuid4()),
                content=unread_body(),
                headers={
                    "authorization": f"Bearer {token}",
                    "content-type": "multipart/form-data; boundary=test",
                },
            )
            assert response.status_code == 403
            assert response.json()["responseKey"] == "FORBIDDEN"

        await forbidden()
        first = asyncio.create_task(client.post(path.format(urn=uuid4()), files=files, headers=headers))
        try:
            await asyncio.wait_for(entered.wait(), timeout=2)
            await forbidden()
            result = await client.post(
                path.format(urn=uuid4()),
                content=unread_body(),
                headers={**headers, "content-type": "multipart/form-data; boundary=test"},
            )
            assert result.status_code == 503
            assert result.headers["retry-after"] == "1"
            assert (await client.get("/health")).status_code == 200
        finally:
            release.set()
            response = await first
        assert response.status_code == 201
        assert (await client.post(path.format(urn=uuid4()), files=files, headers=headers)).status_code == 201


@pytest.mark.asyncio
async def test_dependency_failures_affect_readiness_only(tmp_path):
    storage = AsyncMock()
    storage.ready.side_effect = [False, True, True]
    records = AsyncMock()
    records.ready.side_effect = [ConnectionError("offline"), True]
    app = create_app(Settings(local_directory=tmp_path), storage=storage, records=records)
    async with running(app) as client:
        for _ in range(2):
            response = await client.get("/ready")
            assert response.status_code == 503
            assert response.json()["responseKey"] == "SERVICE_UNAVAILABLE"
            assert (await client.get("/health")).status_code == 200
        assert (await client.get("/ready")).status_code == 200


@pytest.mark.asyncio
async def test_shutdown_closes_remaining_clients_when_one_disconnect_fails(tmp_path, monkeypatch):
    settings = Settings(
        local_directory=tmp_path,
        bucket="documents",
        database_url="postgresql://unused",
        mongo_url="mongodb://unused",
        rate_limit_url="redis://unused",
    )
    mongo = AsyncMock()
    mongo.disconnect.side_effect = RuntimeError("disconnect failed")
    postgres, storage, rate = AsyncMock(), AsyncMock(), AsyncMock()
    monkeypatch.setattr("application.MongoDatabaseUtility", Mock(return_value=mongo))
    monkeypatch.setattr("application.BlacklistRepository.list", AsyncMock(return_value=[]))
    monkeypatch.setattr("application.PostgresDatabaseUtility", Mock(return_value=postgres))
    monkeypatch.setattr("application.S3StorageUtility", Mock(return_value=storage))
    monkeypatch.setattr("application.Redis.from_url", Mock(return_value=rate))
    app = create_app(settings)
    with pytest.raises(RuntimeError, match="disconnect failed"):
        async with app.router.lifespan_context(app):
            assert app.state.blacklist.ready
    mongo.disconnect.assert_awaited_once()
    postgres.disconnect.assert_awaited_once()
    storage.close.assert_awaited_once()
    rate.aclose.assert_awaited_once()


@pytest.mark.asyncio
async def test_rate_limit_exempts_probes_and_resets_after_window(tmp_path, monkeypatch):
    now = 100
    monkeypatch.setattr("middlewares.access.rate_limit.time", SimpleNamespace(monotonic=lambda: now))
    limit = RateLimitDTO(requests=1, window_seconds=60)
    app = create_app(Settings(local_directory=tmp_path), rate_limit=limit)
    headers = credentials(app)
    async with running(app) as client:
        first = await client.get("/identity", headers=headers)
        assert first.status_code == 200
        assert first.headers["x-ratelimit-limit"] == "1"
        assert first.headers["x-ratelimit-remaining"] == "0"
        now += 12
        rejected = await client.get("/identity", headers=headers)
        assert rejected.status_code == 429
        assert rejected.headers["retry-after"] == "48"
        assert rejected.json()["responseKey"] == "TOO_MANY_REQUESTS"
        assert (await client.get("/ready")).status_code == 200
        assert (await client.get("/health")).status_code == 200
        now += 48
        assert (await client.get("/identity", headers=headers)).status_code == 200


@pytest.mark.asyncio
async def test_brotli_negotiation_through_complete_middleware_stack(tmp_path):
    app = create_app(Settings(local_directory=tmp_path))
    payload = b"compressible text " * 512

    @app.get("/buffered")
    async def buffered():
        return PlainTextResponse(payload, headers={"etag": '"example"'})

    @app.get("/cookie")
    async def cookie():
        response = PlainTextResponse(payload)
        response.set_cookie("session", "test")
        return response

    @app.get("/stream")
    async def stream():
        async def chunks():
            yield payload
            yield payload

        return StreamingResponse(chunks(), media_type="text/plain")

    headers = {**credentials(app), "accept-encoding": "br"}
    async with running(app) as client:
        # Inspect wire bytes before httpx can automatically decompress the response.
        async with client.stream("GET", "/buffered", headers=headers) as response:
            assert response.status_code == 200
            assert response.headers["content-encoding"] == "br"
            assert response.headers["etag"] == 'W/"example"'
            assert "accept-encoding" in response.headers["vary"].lower()
            raw = b"".join([part async for part in response.aiter_raw()])
            assert int(response.headers["content-length"]) == len(raw) < len(payload)
            assert brotli.decompress(raw) == payload
        refused = await client.get("/buffered", headers={**headers, "accept-encoding": "br;q=0"})
        assert "content-encoding" not in refused.headers
        assert refused.content == payload
        cookie_response = await client.get("/cookie", headers=headers)
        assert "set-cookie" in cookie_response.headers
        assert "content-encoding" not in cookie_response.headers
        streamed = await client.get("/stream", headers=headers)
        assert "content-encoding" not in streamed.headers
        assert streamed.content == payload * 2


@pytest.mark.asyncio
async def test_unhandled_failure_preserves_correlation_and_redacts_logs(tmp_path):
    from startup import logger

    app = create_app(Settings(local_directory=tmp_path))

    @app.get("/failure/{identifier}")
    async def fail(identifier: str):
        raise RuntimeError(f"private details about {identifier}")

    logs = []
    sink = logger.add(lambda message: logs.append(str(message)))
    try:
        async with running(app) as client:
            result = await client.get("/failure/sensitive-value", headers=credentials(app))
    finally:
        logger.remove(sink)
    assert result.status_code == 500
    urn = result.json()["transactionUrn"]
    assert urn and urn == result.headers["x-transaction-urn"]
    assert result.headers["x-content-type-options"] == "nosniff"
    combined = "".join(logs)
    assert urn in combined and "RuntimeError" in combined and "status=500" in combined
    assert "private details" not in combined + result.text
    assert "sensitive-value" not in combined + result.text


# The variables of Settings.from_env that do not start with WAREHOUSE_.
UNPREFIXED = (
    "BLACKLIST_MAX_STALE_SECONDS",
    "CLAMD_SOCKET",
    "DATABASE_URL",
    "DOCUMENT_SCAN_POLICY",
    "JWT_PREVIOUS_REFRESH_SECRET",
    "JWT_PREVIOUS_SECRET",
    "JWT_REFRESH_SECRET",
    "JWT_SECRET",
    "LOCAL_DOCUMENT_DIR",
    "MAX_CONCURRENT_UPLOADS",
    "METRICS_TOKEN",
    "MONGO_URL",
    "PROJECT_NAME",
    "RATE_LIMIT_REDIS_URL",
    "REDIS_URL",
    "STORAGE_BUCKET",
)


@pytest.fixture
def environment(monkeypatch):
    """The process environment without any setting, for tests of Settings.from_env."""
    for name in [*UNPREFIXED, *(key for key in os.environ if key.startswith("WAREHOUSE_"))]:
        monkeypatch.delenv(name, raising=False)
    return monkeypatch


def test_warehouse_settings_defaults(environment):
    settings = Settings.from_env()
    local = Path(".local/documents")
    assert settings.warehouse_database == str(local / "warehouse.duckdb")
    assert settings.warehouse_backup_directory == local / "backups"
    assert (settings.warehouse_allow_motherduck, settings.warehouse_force_takeover) == (False, False)
    assert (settings.warehouse_source, settings.warehouse_scale) == ("FIXTURE", 0.01)
    assert (settings.warehouse_threads, settings.warehouse_memory_limit) == (2, "")
    assert settings.warehouse_build_timeout_seconds == 900
    assert settings.warehouse_run_timeout_seconds == 3600
    assert settings.warehouse_prune_interval_seconds == 3600
    assert settings.warehouse_backup_interval_seconds == 86400
    assert settings.warehouse_integrity_interval_seconds == 21600
    assert (settings.warehouse_backup_keep, settings.warehouse_audit_retention_days) == (3, 400)


class Recorded(dict):
    """A process environment that records which names are read from it."""

    def __init__(self, values):
        super().__init__(values)
        self.names = set()

    def get(self, name, default=None):
        self.names.add(name)
        return super().get(name, default)


def test_env_example_lists_every_warehouse_setting_and_gives_the_defaults(environment):
    root = Path(__file__).resolve().parents[1]
    example = root / ".env.example"
    if not example.exists() and not (root / "configurations").is_dir():
        pytest.skip("Not a source checkout: the installed-wheel run in CI copies no .env.example")
    assert example.is_file()
    listed = dotenv_values(example)
    defaults = Settings.from_env()

    process = Recorded(listed)
    environment.setattr(os, "environ", process)
    settings = Settings.from_env()
    read = {name for name in process.names if name.startswith("WAREHOUSE_")}
    assert "WAREHOUSE_DATABASE" in read
    assert read <= listed.keys()
    # A signing key that is not set is random.
    keys = {"jwt_secret": "-", "refresh_secret": "-"}
    assert replace(settings, **keys) == replace(defaults, **keys)


def test_every_warehouse_setting_is_read_from_its_variable(environment, tmp_path):
    values = {
        "WAREHOUSE_DATABASE": str(tmp_path / "data" / "w.duckdb"),
        "WAREHOUSE_ALLOW_MOTHERDUCK": "1",
        "WAREHOUSE_FORCE_TAKEOVER": "TRUE",
        "WAREHOUSE_SOURCE": "TPCH",
        "WAREHOUSE_SCALE": "0.5",
        "WAREHOUSE_THREADS": "7",
        "WAREHOUSE_MEMORY_LIMIT": "512 MiB",
        "WAREHOUSE_BUILD_TIMEOUT_SECONDS": "11",
        "WAREHOUSE_RUN_TIMEOUT_SECONDS": "12",
        "WAREHOUSE_PRUNE_INTERVAL_SECONDS": "13",
        "WAREHOUSE_BACKUP_INTERVAL_SECONDS": "14",
        "WAREHOUSE_INTEGRITY_INTERVAL_SECONDS": "15",
        "WAREHOUSE_BACKUP_DIR": str(tmp_path / "copies"),
        "WAREHOUSE_BACKUP_KEEP": "16",
        "WAREHOUSE_AUDIT_RETENTION_DAYS": "17",
    }
    for name, value in values.items():
        environment.setenv(name, value)
    settings = Settings.from_env()
    assert settings.warehouse_database == values["WAREHOUSE_DATABASE"]
    assert (settings.warehouse_allow_motherduck, settings.warehouse_force_takeover) == (True, True)
    assert (settings.warehouse_source, settings.warehouse_scale) == ("TPCH", 0.5)
    assert (settings.warehouse_threads, settings.warehouse_memory_limit) == (7, "512 MiB")
    assert settings.warehouse_build_timeout_seconds == 11
    assert settings.warehouse_run_timeout_seconds == 12
    assert settings.warehouse_prune_interval_seconds == 13
    assert settings.warehouse_backup_interval_seconds == 14
    assert settings.warehouse_integrity_interval_seconds == 15
    assert settings.warehouse_backup_directory == tmp_path / "copies"
    assert (settings.warehouse_backup_keep, settings.warehouse_audit_retention_days) == (16, 17)
    assert not list(tmp_path.iterdir()), "Reading the settings creates nothing"


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("WAREHOUSE_DATABASE", ":memory:", "file path or md:"),
        ("WAREHOUSE_DATABASE", "motherduck:analytics", "file path or md:"),
        ("WAREHOUSE_DATABASE", "MD:analytics", "file path or md:"),
        ("WAREHOUSE_DATABASE", " md:analytics", "file path or md:"),
        ("WAREHOUSE_DATABASE", "   ", "file path or md:"),
        ("WAREHOUSE_DATABASE", "md:", "md:<name>"),
        ("WAREHOUSE_DATABASE", "md:analytics?motherduck_token=secret", "md:<name>"),
        ("WAREHOUSE_DATABASE", "md:analytics", "WAREHOUSE_ALLOW_MOTHERDUCK"),
        ("WAREHOUSE_ALLOW_MOTHERDUCK", "yes", "true or false"),
        ("WAREHOUSE_FORCE_TAKEOVER", "on", "true or false"),
        ("WAREHOUSE_SOURCE", "fixture", "FIXTURE or TPCH"),
        ("WAREHOUSE_SCALE", "0", "finite and positive"),
        ("WAREHOUSE_SCALE", "-1", "finite and positive"),
        ("WAREHOUSE_SCALE", "nan", "finite and positive"),
        ("WAREHOUSE_SCALE", "inf", "finite and positive"),
        ("WAREHOUSE_SCALE", "large", "WAREHOUSE_SCALE must be a number"),
        ("WAREHOUSE_THREADS", "0", "from 1 to 64"),
        ("WAREHOUSE_THREADS", "65", "from 1 to 64"),
        ("WAREHOUSE_THREADS", "2.5", "WAREHOUSE_THREADS must be a whole number"),
        ("WAREHOUSE_MEMORY_LIMIT", "8", "size such as"),
        ("WAREHOUSE_MEMORY_LIMIT", "80%", "size such as"),
        ("WAREHOUSE_MEMORY_LIMIT", "-1", "size such as"),
        ("WAREHOUSE_MEMORY_LIMIT", "0GB", "size such as"),
        ("WAREHOUSE_MEMORY_LIMIT", "unlimited", "size such as"),
        ("WAREHOUSE_BUILD_TIMEOUT_SECONDS", "0", "at least 1"),
        ("WAREHOUSE_RUN_TIMEOUT_SECONDS", "899", "below the build timeout"),
        ("WAREHOUSE_PRUNE_INTERVAL_SECONDS", "-1", "cannot be negative"),
        ("WAREHOUSE_BACKUP_INTERVAL_SECONDS", "-1", "cannot be negative"),
        ("WAREHOUSE_INTEGRITY_INTERVAL_SECONDS", "-1", "cannot be negative"),
        ("WAREHOUSE_BACKUP_KEEP", "0", "from 1 to 30"),
        ("WAREHOUSE_BACKUP_KEEP", "31", "from 1 to 30"),
        ("WAREHOUSE_AUDIT_RETENTION_DAYS", "0", "at least 1"),
    ],
)
def test_invalid_warehouse_settings_are_refused(environment, name, value, message):
    environment.setenv(name, value)
    with pytest.raises(ValueError, match=message):
        Settings.from_env()


@pytest.mark.parametrize(
    "values",
    [
        {"WAREHOUSE_THREADS": "1", "WAREHOUSE_BACKUP_KEEP": "1"},
        {"WAREHOUSE_THREADS": "64", "WAREHOUSE_BACKUP_KEEP": "30"},
        {"WAREHOUSE_BUILD_TIMEOUT_SECONDS": "1", "WAREHOUSE_RUN_TIMEOUT_SECONDS": "1"},
        {
            "WAREHOUSE_PRUNE_INTERVAL_SECONDS": "0",
            "WAREHOUSE_BACKUP_INTERVAL_SECONDS": "0",
            "WAREHOUSE_INTEGRITY_INTERVAL_SECONDS": "0",
        },
        {"WAREHOUSE_MEMORY_LIMIT": "8gb"},
        {"WAREHOUSE_ALLOW_MOTHERDUCK": "0", "WAREHOUSE_FORCE_TAKEOVER": "0"},
    ],
)
def test_limits_of_the_warehouse_settings_are_allowed(environment, values):
    for name, value in values.items():
        environment.setenv(name, value)
    settings = Settings.from_env()
    assert settings.warehouse_memory_limit == values.get("WAREHOUSE_MEMORY_LIMIT", "")
    assert (settings.warehouse_allow_motherduck, settings.warehouse_force_takeover) == (False, False)


def test_motherduck_database_has_no_local_backups(environment):
    environment.setenv("WAREHOUSE_DATABASE", "md:analytics")
    environment.setenv("WAREHOUSE_ALLOW_MOTHERDUCK", "true")
    with pytest.raises(ValueError, match="WAREHOUSE_BACKUP_INTERVAL_SECONDS must be 0"):
        Settings.from_env()
    environment.setenv("WAREHOUSE_BACKUP_INTERVAL_SECONDS", "0")
    settings = Settings.from_env()
    assert settings.warehouse_database == "md:analytics"
    assert settings.warehouse_backup_directory is None


def test_the_database_and_its_backups_are_kept_in_the_local_directory(tmp_path):
    settings = Settings(local_directory=tmp_path)
    assert settings.warehouse_database == str(tmp_path / "warehouse.duckdb")
    assert settings.warehouse_backup_directory == tmp_path / "backups"


def test_database_path_is_kept_as_text(tmp_path):
    settings = Settings(warehouse_database=tmp_path / "w.duckdb")
    assert settings.warehouse_database == str(tmp_path / "w.duckdb")
    assert settings.warehouse_backup_directory == tmp_path / "backups"
    for value in (None, 1, b"w.duckdb"):
        with pytest.raises(TypeError):
            Settings(warehouse_database=value)


def test_production_needs_an_explicit_warehouse_location_and_memory_limit(tmp_path):
    base = {
        "environment": "production",
        "database_url": "postgresql://localhost/test",
        "bucket": "private",
        "jwt_secret": "j" * 48,
        "refresh_secret": "r" * 48,
    }
    database = tmp_path / "w.duckdb"
    for changes, message in [
        ({"warehouse_database": database}, "WAREHOUSE_MEMORY_LIMIT"),
        ({"warehouse_memory_limit": "8GB"}, "absolute WAREHOUSE_DATABASE"),
        ({"warehouse_database": "w.duckdb", "warehouse_memory_limit": "8GB"}, "absolute WAREHOUSE_DATABASE"),
        (
            {
                "warehouse_database": database,
                "warehouse_memory_limit": "8GB",
                "warehouse_backup_directory": Path("backups"),
            },
            "absolute WAREHOUSE_BACKUP_DIR",
        ),
    ]:
        with pytest.raises(ValueError, match=message):
            Settings(**base, **changes)
    Settings(**base, warehouse_database=database, warehouse_memory_limit="8GB")
    Settings(
        **base,
        warehouse_database="md:analytics",
        warehouse_allow_motherduck=True,
        warehouse_backup_interval_seconds=0,
        warehouse_memory_limit="8GB",
    )

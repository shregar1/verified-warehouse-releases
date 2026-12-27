import os
import sqlite3
from contextlib import closing
from unittest.mock import AsyncMock
from uuid import UUID, uuid4

import httpx
import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient
from sqlalchemy import text

from application import create_app
from configurations.runtime import Settings
from constants.api.action import APIAction
from constants.api.base_url import APIBaseURL
from constants.api.definition import APIS, APIDefinition
from constants.api.resource import APIResource
from constants.api.version import APIVersion
from constants.layer.middleware import Middleware
from controllers.api.v1.abstraction import IV1Controller
from decorators.api import api
from dtos.middleware.path import APIPathDTO
from exceptions.http import NotFoundException
from factories.middleware import MiddlewareFactory
from middlewares import StaffAccessLogMiddleware, TransactionLogMiddleware
from migrations import migrate
from repositories.middleware_log import MiddlewareLogRepository
from services.transaction_log import TransactionLogWriter
from startup import logger
from tests.conftest import disposable_databases
from utilities import metrics

# No warehouse operation returns a private record, so these tests add an operation of their own.
PRIVATE_READ = APIDefinition.RELEASE_FETCH.model_copy(
    update={
        "path": APIPathDTO(
            base_url=APIBaseURL.API,
            version=APIVersion.V1,
            resource=APIResource.RELEASE,
            parts=("{urn}",),
            action=APIAction.FETCH,
        ),
        "operation_id": "private_record_fetch",
        "private_data": "PRIVATE_RECORD",
        "response_model": None,
        "responses": {},
    }
)
RECORD = uuid4()


class PrivateReadController(IV1Controller):
    @api(PRIVATE_READ)
    async def handle(self, urn: UUID) -> dict[str, str]:
        if urn != RECORD:
            raise NotFoundException("No such record")
        return {"content": "private contents"}


def app_with_private_read(monkeypatch, settings):
    """The application with the private read, and beside it a route that no definition marks as private."""
    monkeypatch.setattr("application.APIS", (*APIS, PRIVATE_READ))
    app = create_app(settings)
    router = APIRouter()
    PrivateReadController.register(router)

    @router.get("/plain/{urn}")
    async def plain(urn: UUID) -> dict[str, str]:
        return {"content": "public contents"}

    app.include_router(router)
    return app


@pytest.fixture
def private_record(tmp_path, monkeypatch):
    app = app_with_private_read(monkeypatch, Settings(local_directory=tmp_path))
    token = app.state.jwt.create_access_token("owner", user_type_code="ADMIN", tenant_urn="tenant")
    with TestClient(app) as client:
        yield client, PRIVATE_READ.url.format(urn=RECORD), {"authorization": f"Bearer {token}"}


def test_transaction_and_staff_events(private_record, tmp_path):
    registry = MiddlewareFactory().registry()
    assert registry[Middleware.STAFF_ACCESS_LOG] is StaffAccessLogMiddleware
    assert registry[Middleware.TRANSACTION_LOG] is TransactionLogMiddleware
    client, url, headers = private_record
    unknown = uuid4()
    messages = []
    sink = logger.add(lambda message: messages.append(message.record["message"]))
    try:
        denied = client.get(url)
        missing = client.get(PRIVATE_READ.url.format(urn=unknown), headers=headers)
        plain = client.get(f"/plain/{RECORD}", headers=headers)
        read = client.get(url + "?secret=private-query", headers=headers)
    finally:
        logger.remove(sink)

    responses = [denied, missing, plain, read]
    assert [r.status_code for r in responses] == [401, 404, 200, 200]
    transactions = [m for m in messages if m.startswith("transaction ")]
    assert len(transactions) == len(responses)
    for response, event in zip(responses, transactions, strict=True):
        assert response.headers["x-transaction-urn"] in event
        assert f"status={response.status_code}" in event
        assert str(RECORD) not in event and str(unknown) not in event
    assert PRIVATE_READ.url in transactions[-1]
    with closing(sqlite3.connect(tmp_path / "middleware.sqlite3")) as connection:
        connection.row_factory = sqlite3.Row
        audits = [dict(row) for row in connection.execute("SELECT * FROM staff_access_log")]
    # Only the successful private read is audited.
    assert audits[0].pop("created_at")
    assert audits == [
        {
            "transaction_urn": read.headers["x-transaction-urn"],
            "api_name": PRIVATE_READ.operation_id,
            "data_kind": "PRIVATE_RECORD",
            "record_urn": str(RECORD),
            "user_urn": "owner",
            "tenant_urn": "tenant",
            "ip_address": "unknown",
        }
    ]
    for value in (headers["authorization"].split()[1], "private contents", "private-query"):
        assert value not in "".join(messages) + str(audits)


def test_audit_failure_withholds_private_response(private_record, tmp_path):
    client, url, headers = private_record
    assert client.get(url, headers=headers).status_code == 200

    with closing(sqlite3.connect(tmp_path / "middleware.sqlite3")) as connection:
        connection.execute("DROP TABLE staff_access_log")
    assert client.get("/ready").status_code == 503
    failures = metrics._COUNTERS["staff_access_log_failures"]
    response = client.get(url, headers=headers)
    assert response.status_code == 500
    assert metrics._COUNTERS["staff_access_log_failures"] == failures + 1
    assert "private contents" not in response.text
    assert "staff_access_log" not in response.text
    assert response.headers["x-transaction-urn"] == response.json()["transactionUrn"]


def test_local_shutdown_flushes_transactions(tmp_path):
    app = create_app(Settings(local_directory=tmp_path, metrics_token="m" * 40))
    with TestClient(app) as client:
        # Probes and scrapes are counted by metrics and kept out of the table.
        assert client.get("/health").status_code == 200
        assert client.get("/ready").status_code == 200
        assert client.get("/metrics", headers={"authorization": "Bearer " + "m" * 40}).status_code == 200
        first = client.get("/secret-record?private=value")
        denied = client.get("/secret-record")
    with closing(sqlite3.connect(tmp_path / "middleware.sqlite3")) as connection:
        rows = connection.execute(
            "SELECT transaction_urn, method, route, status, elapsed_ms, user_urn FROM transaction_log ORDER BY rowid"
        ).fetchall()
    assert len(rows) == 2
    for row, response, template in zip(rows, [first, denied], ["unmatched", "unmatched"], strict=True):
        assert row[:4] == (response.headers["x-transaction-urn"], "GET", template, response.status_code)
        assert row[4] >= 0 and row[5] is None


@pytest.mark.asyncio
@pytest.mark.skipif(
    not os.getenv("WAREHOUSE_TEST_DATABASE_URL"), reason="No disposable PostgreSQL configured"
)
async def test_postgres_middleware_persistence(tmp_path, monkeypatch):
    async with disposable_databases(1) as (database,):
        assert await migrate(database) == ["0001_middleware_logs.sql"]
        assert await migrate(database) == []
        app = app_with_private_read(
            monkeypatch, Settings(local_directory=tmp_path, database_url=database.url)
        )
        token = app.state.jwt.create_access_token("admin", user_type_code="ADMIN", tenant_urn="test")
        async with app.router.lifespan_context(app):
            assert await app.state.logs.ready()
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app),
                base_url="http://test",
                headers={"authorization": f"Bearer {token}"},
            ) as client:
                read = await client.get(PRIVATE_READ.url.format(urn=RECORD))
                assert read.status_code == 200
                correlation = UUID(read.headers["x-transaction-urn"])
                audit = await database.fetch_one(
                    text("SELECT * FROM public.staff_access_log WHERE transaction_urn=:urn").bindparams(
                        urn=correlation
                    )
                )
                assert audit["record_urn"] == RECORD
                assert (audit["user_urn"], audit["tenant_urn"]) == ("admin", "test")
        # The shutdown wrote the queued summary.
        summary = await database.fetch_one(
            text("SELECT * FROM public.transaction_log WHERE transaction_urn=:urn").bindparams(
                urn=correlation
            )
        )
        assert (summary["status"], summary["route"], summary["user_urn"]) == (200, PRIVATE_READ.url, "admin")


@pytest.mark.asyncio
@pytest.mark.parametrize("name", ["middleware.sqlite3", "."], ids=["file", "directory"])
async def test_local_log_readiness_requires_a_writable_store(tmp_path, name):
    logs = MiddlewareLogRepository(None, tmp_path)
    await logs.initialize()
    assert await logs.ready()
    target = tmp_path / name
    mode = target.stat().st_mode
    target.chmod(mode & ~0o222)
    try:
        # SQLite still reads such a store while every write to it fails. Only an account that ignores
        # permissions, such as root, can still write, and it stays ready.
        assert await logs.ready() is os.access(target, os.W_OK)
    finally:
        target.chmod(mode)
    assert await logs.ready()


@pytest.mark.asyncio
async def test_transaction_writer_continues_after_failure():
    repository = AsyncMock()
    repository.record_transactions.side_effect = [OSError("offline"), None]
    writer = TransactionLogWriter(repository)
    writer.MAX_BATCH = 1
    async with writer.running():
        writer.record({"status": 401})
        writer.record({"status": 200})
    assert repository.record_transactions.await_count == 2
    repository.record_transactions.assert_awaited_with([{"status": 200}])


@pytest.mark.asyncio
async def test_lost_transaction_summaries_are_counted():
    repository = AsyncMock()
    repository.record_transactions.side_effect = OSError("offline")
    writer = TransactionLogWriter(repository)
    writer.MAX_QUEUED = 2
    before = metrics._COUNTERS["transaction_log_drops"]
    writer.record({"status": 200})  # no worker yet
    async with writer.running():
        for _ in range(3):  # the third exceeds the queue
            writer.record({"status": 200})
    # One offline, one overflow and a failed batch of two.
    assert metrics._COUNTERS["transaction_log_drops"] == before + 4

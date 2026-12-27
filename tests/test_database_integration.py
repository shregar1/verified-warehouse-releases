"""The repository base class, the migration history and the access logs, on a model of their own.

Set WAREHOUSE_TEST_DATABASE_URL to a disposable PostgreSQL server: each test creates its own databases
there and drops them. Never uses DATABASE_URL."""

import asyncio
import os
from uuid import uuid4

import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError

import migrations
from exceptions.http import ForbiddenException
from repositories.middleware_log import MiddlewareLogRepository
from tests.conftest import disposable_databases
from tests.test_database import Parcel, ParcelLine, ParcelRepository
from utilities.request.context import clear_request_context, set_request_context

pytestmark = [
    pytest.mark.asyncio,
    pytest.mark.skipif(
        not os.getenv("WAREHOUSE_TEST_DATABASE_URL"), reason="No disposable PostgreSQL configured"
    ),
]


@pytest_asyncio.fixture
async def parcels():
    """A ParcelRepository on a database of the test's own."""
    async with disposable_databases(1) as (db,):
        async with db.transaction() as connection:
            await connection.run_sync(Parcel.__table__.create)
        try:
            yield ParcelRepository(postgres_database=db)
        finally:
            clear_request_context()


def parcel():
    return {"urn": uuid4(), "owner": "sample", "label": "first", "units": 27}


async def test_migrations_apply_once_and_refuse_a_changed_history(monkeypatch, tmp_path):
    async with disposable_databases(1) as (database,):
        assert await migrations.migrate(database) == list(migrations._scripts())
        assert await migrations.migrate(database) == []
        assert await MiddlewareLogRepository(database, tmp_path).ready()
        scripts = migrations._scripts()
        scripts[next(iter(scripts))] += "\n-- changed after deployment"
        monkeypatch.setattr(migrations, "_scripts", lambda: scripts)
        with pytest.raises(RuntimeError, match="history differs"):
            await migrations.migrate(database)


async def test_parcel_row_lock_and_multiple_writes_roll_back_together(parcels):
    database = parcels.postgres_database
    set_request_context(user_urn="sample")
    original, extra = parcel(), parcel()
    table = Parcel.__table__
    saved = await parcels.record(**original)
    query = select(table.c.id).where(table.c.id == saved.id).with_for_update(nowait=True)
    with pytest.raises(RuntimeError, match="cancel service"):
        async with database.transaction():
            assert await parcels.lock(saved.id) == saved
            # A different task must neither join the transaction nor be able to take the lock.
            with pytest.raises(DBAPIError) as error:
                await asyncio.create_task(database.fetch_one(query))
            assert error.value.orig.sqlstate == "55P03"
            await parcels.patch(saved.id, {"label": "changed"})
            await parcels.record(**extra)
            assert (await parcels.find_by_id(saved.id)).label == "changed"
            raise RuntimeError("cancel service")
    assert await database.fetch_one(query)
    assert await parcels.find_by_id(saved.id) == saved
    assert await parcels.find_by_urn(str(extra["urn"])) is None


async def test_parcel_invalid_raw_sql_is_refused_and_savepoint_recovers(parcels):
    database = parcels.postgres_database
    values = parcel()
    saved = await parcels.record(**values)
    async with database.transaction():
        with pytest.raises(IntegrityError) as error:
            await parcels.record(**values)
        assert error.value.orig.sqlstate == "23505"
        with pytest.raises(IntegrityError) as error:
            async with database.transaction() as connection:
                await connection.exec_driver_sql(
                    "UPDATE public.test_parcel SET units = 0 WHERE id = $1", (saved.id,)
                )
        assert error.value.orig.sqlstate == "23514"
        assert await parcels.find_by_urn(str(saved.urn)) == saved


async def test_generated_constraints_and_row_ownership(parcels):
    database = parcels.postgres_database
    async with database.transaction() as connection:
        await connection.run_sync(ParcelLine.__table__.create)
        saved = await parcels.record(**parcel())
        set_request_context(user_urn="other")
        assert await parcels.find_by_id(saved.id) is None
        with pytest.raises(ForbiddenException):
            await parcels.record(**parcel())
        for parent, units, code, state, sqlstate in [
            (-1, 2, "ok", "new", "23503"),
            (saved.id, 0, "ok", "new", "23514"),
            (saved.id, 3, "ok", "new", "23514"),
            (saved.id, 2, "x", "new", "23514"),
            (saved.id, 2, "ok", "unknown", "23514"),
        ]:
            with pytest.raises(IntegrityError) as error:
                async with database.transaction():
                    await connection.exec_driver_sql(
                        "INSERT INTO public.test_parcel_line(parcel_id, units, code, state) "
                        "VALUES ($1, $2, $3, $4)",
                        (parent, units, code, state),
                    )
            assert error.value.orig.sqlstate == sqlstate


async def test_tenant_is_part_of_row_ownership_even_when_null(parcels):
    set_request_context(user_urn="sample", tenant_urn="a")
    scoped = await parcels.record(**parcel())
    assert scoped.tenant_urn == "a"
    assert await parcels.find_by_urn(str(scoped.urn)) == scoped
    set_request_context(tenant_urn=None)
    unscoped = await parcels.record(**parcel())
    assert await parcels.find_by_id(unscoped.id) == unscoped
    assert await parcels.find_by_urn(str(scoped.urn)) is None
    set_request_context(tenant_urn="b")
    assert await parcels.find_by_id(scoped.id) is None
    assert await parcels.find_by_id(unscoped.id) is None


async def test_reader_role_cannot_pass_log_readiness(tmp_path):
    async with disposable_databases(1) as (database,):
        await migrations.migrate(database)
        logs = MiddlewareLogRepository(database, tmp_path)
        # Roll back both the generated role and its grants.
        reader = "warehouse_reader_" + uuid4().hex
        async with database.transaction() as conn:
            await conn.exec_driver_sql(f"CREATE ROLE {reader} NOLOGIN")
            await conn.exec_driver_sql(
                f"GRANT SELECT ON public.transaction_log, public.staff_access_log TO {reader}"
            )
            await conn.exec_driver_sql(f"SET LOCAL ROLE {reader}")
            assert not await logs.ready()
            await conn.rollback()
        assert await logs.ready()


async def test_log_readiness_requires_a_writable_connection(tmp_path):
    async with disposable_databases(1) as (database,):
        await migrations.migrate(database)
        logs = MiddlewareLogRepository(database, tmp_path)
        assert await logs.ready()
        # A read-only server or session keeps its grants, so they alone say nothing about writing.
        async with database.transaction() as connection:
            await connection.exec_driver_sql("SET TRANSACTION READ ONLY")
            assert not await logs.ready()
        assert await logs.ready()


async def test_log_readiness_refuses_a_server_in_recovery(tmp_path):
    async with disposable_databases(1) as (database,):
        await migrations.migrate(database)
        logs = MiddlewareLogRepository(database, tmp_path)
        # A real standby also reports transaction_read_only, so it cannot show this condition on its own.
        # A function of the same name, searched ahead of pg_catalog, answers for recovery alone.
        async with database.transaction() as connection:
            await connection.exec_driver_sql("CREATE SCHEMA standby")
            await connection.exec_driver_sql(
                "CREATE FUNCTION standby.pg_is_in_recovery() RETURNS boolean LANGUAGE sql AS 'SELECT true'"
            )
            assert await logs.ready()
            await connection.exec_driver_sql("SET LOCAL search_path = standby, pg_catalog")
            assert not await logs.ready()
        assert await logs.ready()

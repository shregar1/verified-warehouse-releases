import asyncio
import re
from collections.abc import Mapping
from contextlib import asynccontextmanager
from typing import Any, Literal
from unittest.mock import Mock
from uuid import UUID

import pytest
from sqlalchemy import ColumnElement, and_, insert
from sqlalchemy.dialects.postgresql.asyncpg import dialect
from sqlalchemy.schema import CreateTable

from migrations import _scripts
from models.abstraction import IModel
from models.fields import ForeignKeyField, IntegerField, StringField, UUIDField
from models.middleware_log import metadata as log_metadata
from repositories.abstraction import IRepository
from utilities.database.postgres import PostgresDatabaseUtility
from utilities.request.context import get_request_context


# The model, repository and child table of the database tests. No migration creates their tables.
class Parcel(IModel):
    __tablename__ = "test_parcel"

    id: int
    urn: UUID = UUIDField(unique=True)
    owner: str = StringField(min_length=1)
    tenant_urn: str | None = None
    label: str = StringField(min_length=1)
    units: int = IntegerField(gt=0)

    @property
    def entity(self) -> str:
        return "Parcel"


class ParcelRepository(IRepository):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(model=Parcel, **kwargs)

    def _belongs_to(self, row: Mapping[str, Any], user_urn: str) -> ColumnElement[bool]:
        return and_(
            row["owner"] == user_urn,
            row["tenant_urn"].is_not_distinct_from(get_request_context("tenant_urn")),
        )

    async def record(self, urn: UUID, owner: str, label: str, units: int) -> Parcel:
        values = {
            "urn": urn,
            "owner": owner,
            "tenant_urn": get_request_context("tenant_urn"),
            "label": label,
            "units": units,
        }
        await self._assert_editable(values)
        table = Parcel.__table__
        rows = await self.run_query(insert(table).values(values).returning(*table.c))
        return rows[0]

    @property
    def entity(self) -> str:
        return "ParcelRepository"


class ParcelLine(IModel):
    __tablename__ = "test_parcel_line"

    id: int
    parcel_id: int = ForeignKeyField(references="public.test_parcel.id")
    units: int = IntegerField(gt=0, lt=11, multiple_of=2)
    code: str = StringField(min_length=2, max_length=9)
    state: Literal["new", "final"]


def test_postgres_ddl_enforces_field_rules():
    sql = str(CreateTable(ParcelLine.__table__).compile(dialect=dialect()))
    assert "FOREIGN KEY(parcel_id) REFERENCES public.test_parcel (id)" in sql
    assert "CHECK (units > 0 AND units < 11)" in sql
    assert "CHECK (units % 2 = 0)" in sql
    assert "CHECK (char_length(code) >= 2)" in sql
    assert "VARCHAR(9)" in sql
    assert "state IN ('new', 'final')" in sql


def test_log_migration_declares_the_columns_of_the_log_tables():
    sql = "\n".join(_scripts().values())
    declared = {
        name: {line.split()[0] for line in body.splitlines() if line.strip()}
        for name, body in re.findall(r"CREATE TABLE public\.(\w+) \((.*?)\n\);", sql, re.DOTALL)
    }
    for table in log_metadata.tables.values():
        assert declared[table.name] == set(table.c.keys())


@pytest.mark.asyncio
async def test_lock_requires_a_service_transaction():
    repo = ParcelRepository(postgres_database=PostgresDatabaseUtility())
    with pytest.raises(RuntimeError, match="transaction"):
        await repo.lock(1)


@pytest.mark.asyncio
async def test_nested_transactions_reuse_only_the_calling_tasks_connection(monkeypatch):
    engine = Mock()

    @asynccontextmanager
    async def begin():
        connection = Mock()
        connection.begin_nested.return_value = begin_savepoint()
        yield connection

    @asynccontextmanager
    async def begin_savepoint():
        yield

    engine.begin = begin
    monkeypatch.setattr("utilities.database.postgres._engine", lambda *_: engine)
    database = PostgresDatabaseUtility("postgresql://unused")

    async def child_task():
        assert database.current_connection is None
        async with database.transaction() as child:
            return child

    with pytest.raises(ValueError):
        async with database.transaction() as outer:
            async with database.transaction() as nested:
                assert nested is outer
            outer.begin_nested.assert_called_once()
            assert await asyncio.create_task(child_task()) is not outer
            assert database.current_connection is outer
            raise ValueError("cancel service operation")
    assert database.current_connection is None


def test_postgres_engine_receives_positive_timeouts(monkeypatch):
    factory = Mock()
    monkeypatch.setattr("utilities.database.postgres.create_async_engine", factory)
    monkeypatch.setenv("POSTGRES_POOL_TIMEOUT_SECONDS", "7")
    monkeypatch.setenv("POSTGRES_CONNECT_TIMEOUT_SECONDS", "9")
    monkeypatch.setenv("POSTGRES_STATEMENT_TIMEOUT_MS", "8000")
    monkeypatch.setenv("POSTGRES_LOCK_TIMEOUT_MS", "1200")
    database = PostgresDatabaseUtility("postgresql://unused-timeouts")
    assert database.engine is factory.return_value
    options = factory.call_args.kwargs
    assert options["pool_timeout"] == 7
    assert options["connect_args"]["timeout"] == 9
    assert options["connect_args"]["server_settings"] == {"statement_timeout": "8000", "lock_timeout": "1200"}
    monkeypatch.setenv("POSTGRES_LOCK_TIMEOUT_MS", "0")
    with pytest.raises(ValueError, match="timeouts must be positive"):
        PostgresDatabaseUtility()

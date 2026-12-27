"""Shared test support: optional suites, the warehouse fixtures and throwaway PostgreSQL databases."""

import os
from contextlib import asynccontextmanager
from importlib.util import find_spec
from uuid import uuid4

import pytest
from sqlalchemy import make_url

from abstractions.configuration import ConfigurationLayer
from configurations.store import config_store
from utilities.database.postgres import PostgresDatabaseUtility
from utilities.database.target import postgres_url

pytest_plugins = ["tests.warehouse_fixtures"]

# Collect the MCP suites only when the optional SDK is installed.
collect_ignore_glob = ["test_mcp*.py"] if find_spec("mcp") is None else []


@pytest.fixture(scope="session")
def empty_config_directory(tmp_path_factory):
    return tmp_path_factory.mktemp("no-configs")


@pytest.fixture(autouse=True)
def isolated_configuration(monkeypatch, empty_config_directory):
    """Keep the host's configuration out of every test: no MongoDB, no config files, nothing read before."""
    monkeypatch.delenv("MONGO_URL", raising=False)
    monkeypatch.setenv("WAREHOUSE_CONFIG_DIR", str(empty_config_directory))
    monkeypatch.setattr(ConfigurationLayer, "_instances", {})
    monkeypatch.setattr(config_store, "_entries", None)
    monkeypatch.setattr(config_store, "_files", {})


@asynccontextmanager
async def disposable_databases(count):
    """Yield `count` empty databases on the server of WAREHOUSE_TEST_DATABASE_URL, then drop them."""
    admin_url = postgres_url(os.environ["WAREHOUSE_TEST_DATABASE_URL"])
    admin = PostgresDatabaseUtility(admin_url)
    created, databases = [], []
    try:
        async with admin.engine.connect() as connection:
            await connection.execution_options(isolation_level="AUTOCOMMIT")
            for _ in range(count):
                name = "warehouse_test_" + uuid4().hex
                await connection.exec_driver_sql(f'CREATE DATABASE "{name}" TEMPLATE template0')
                created.append(name)
                url = make_url(admin_url).set(database=name).render_as_string(hide_password=False)
                databases.append(PostgresDatabaseUtility(url, pool_size=2))
        yield databases
    finally:
        for database in databases:
            await database.disconnect()
        try:
            async with admin.engine.connect() as connection:
                await connection.execution_options(isolation_level="AUTOCOMMIT")
                for name in created:
                    await connection.exec_driver_sql(f'DROP DATABASE "{name}"')
        finally:
            await admin.disconnect()

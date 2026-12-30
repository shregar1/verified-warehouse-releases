"""Create storage columns atomically. Avoid volatile ALTER defaults during WAL replay."""

import re

from constants.model import Model
from dependencies.repository import RepositoryDependency
from migrations.abstraction import IMigration

FIELDS = RepositoryDependency(Model.RECORD).resolve().fields
BUSINESS = "* EXCLUDE (" + ", ".join(FIELDS) + ")"
CATALOG = {
    "refresh_replay": (
        "scope_hash, request_hash, release_id, artifacts",
        "scope_hash VARCHAR PRIMARY KEY, request_hash VARCHAR, release_id VARCHAR, artifacts JSON",
    ),
    "source_snapshot": ("id, scale", "id VARCHAR PRIMARY KEY, scale DOUBLE"),
    "verified_artifact": (
        "id, product, source, contract, inputs, checks",
        "id VARCHAR PRIMARY KEY, product VARCHAR, source VARCHAR, contract INTEGER, inputs JSON, checks JSON",
    ),
    "release": ("id, artifacts", "id VARCHAR PRIMARY KEY, artifacts JSON"),
    "active_release": ("slot, id", "slot INTEGER PRIMARY KEY, id VARCHAR"),
}
SOURCE = {"orders", "lineitem", "customer", "supplier", "part", "partsupp", "nation", "region"}
COMMON = """
    urn UUID NOT NULL DEFAULT uuid(),
    created_at TIMESTAMP NOT NULL DEFAULT timezone('UTC',now()),
    updated_at TIMESTAMP NOT NULL DEFAULT timezone('UTC',now()),
    is_deleted BOOLEAN NOT NULL DEFAULT false,
    metadata JSON NOT NULL DEFAULT '{}'
"""
PRODUCT_FIELDS = """
    uuid() AS urn, timezone('UTC',now()) AS created_at, timezone('UTC',now()) AS updated_at,
    false AS is_deleted, '{}'::JSON AS metadata
"""


@IMigration.step(__name__, "migrations.catalog")
def initialize_catalog(connection):
    for table, (fields, ddl) in CATALOG.items():
        existing = connection.execute(
            """
            SELECT column_name FROM duckdb_columns()
            WHERE database_name=current_database() AND schema_name='main' AND table_name=?
        """,
            [table],
        ).fetchall()
        if existing and ("urn",) in existing:
            continue
        if existing:
            connection.execute(f"ALTER TABLE {table} RENAME TO legacy_{table}")
        connection.execute(f"CREATE TABLE {table} ({ddl}, {COMMON})")
        if existing:
            connection.execute(f"INSERT INTO {table} ({fields}) SELECT {fields} FROM legacy_{table}")
            connection.execute(f"DROP TABLE legacy_{table}")
    connection.execute("INSERT INTO active_release(slot,id) VALUES (1,NULL) ON CONFLICT DO NOTHING")


@IMigration.step(__name__, "migrations.record_columns")
def migrate(connection):
    catalog = connection.execute("""
        SELECT table_name, list(column_name) FROM duckdb_columns()
        WHERE database_name = current_database() AND schema_name = 'main'
        GROUP BY table_name
    """).fetchall()
    for table, columns in catalog:
        if table in SOURCE or re.fullmatch(r"artifact_[0-9a-f]{32}", table):
            if not FIELDS.keys() <= set(columns):
                if set(columns).intersection(FIELDS):
                    raise ValueError("Incomplete warehouse record fields")
                connection.execute(
                    f"CREATE OR REPLACE TABLE {table} AS SELECT *, {PRODUCT_FIELDS} FROM {table}"
                )

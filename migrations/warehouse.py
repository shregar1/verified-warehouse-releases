"""Idempotent schema initialization inside the warehouse owner's transaction."""

from uuid import uuid4

from abstractions.abstraction import ILayer


@ILayer.step(__name__, "migrations.initialize")
def initialize(connection, scale):
    connection.execute("""
        CREATE TABLE IF NOT EXISTS source_snapshot (id VARCHAR PRIMARY KEY, scale DOUBLE);
        CREATE TABLE IF NOT EXISTS verified_artifact (
            id VARCHAR PRIMARY KEY, product VARCHAR, source VARCHAR, contract INTEGER,
            inputs JSON, checks JSON
        );
        CREATE TABLE IF NOT EXISTS release (id VARCHAR PRIMARY KEY, artifacts JSON);
        CREATE TABLE IF NOT EXISTS active_release (slot INTEGER PRIMARY KEY, id VARCHAR);
        INSERT INTO active_release VALUES (1, NULL) ON CONFLICT DO NOTHING;
    """)
    existing = connection.execute("SELECT id, scale FROM source_snapshot").fetchone()
    if existing:
        if existing[1] != scale:
            raise ValueError(
                f"Existing data uses scale {existing[1]}; use that scale or a different database"
            )
        return existing[0]
    connection.install_extension("tpch")
    connection.execute("LOAD tpch")
    connection.execute("CALL dbgen(sf = ?)", [scale])
    source = uuid4().hex
    connection.execute("INSERT INTO source_snapshot VALUES (?, ?)", [source, scale])
    return source

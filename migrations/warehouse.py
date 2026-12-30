"""Idempotent schema initialization inside the warehouse owner's transaction."""

from uuid import uuid4

from migrations.abstraction import IMigration
from migrations.records import initialize_catalog, migrate


@IMigration.step(__name__, "migrations.initialize")
def initialize(connection, scale):
    initialize_catalog(connection)
    existing = connection.execute("SELECT id, scale FROM source_snapshot").fetchone()
    if existing:
        if existing[1] != scale:
            raise ValueError(
                f"Existing data uses scale {existing[1]}; use that scale or a different database"
            )
        migrate(connection)
        return existing[0]
    connection.install_extension("tpch")
    connection.execute("LOAD tpch")
    connection.execute("CALL dbgen(sf = ?)", [scale])
    source = uuid4().hex
    connection.execute("INSERT INTO source_snapshot (id,scale) VALUES (?, ?)", [source, scale])
    migrate(connection)
    return source

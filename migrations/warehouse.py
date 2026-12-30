"""Idempotent schema initialization inside the warehouse owner's transaction.

Import initialize from migrations.warehouse.

Class:
    None.

Method:
    initialize(connection, scale) (Any): Reuse a matching source snapshot or generate a new TPC-H database.

Var:
    None.

Example:
    >>> from migrations.warehouse import initialize
    >>> from inspect import signature
    >>> 'connection' in signature(initialize).parameters
    True
"""

from uuid import uuid4

from migrations.abstraction import IMigration
from migrations.records import initialize_catalog, migrate


@IMigration.step(__name__, "migrations.initialize")
def initialize(connection, scale):
    """Reuse a matching source snapshot or generate a new TPC-H database.

    Args:
        connection (Connection): Open database connection for this unit of work.
        scale (float): TPC-H data generation scale factor.

    Returns:
        Any: Initialize result.

    Raises:
        ValueError: Existing data uses scale existing[1]; use that scale or a different database.
    """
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

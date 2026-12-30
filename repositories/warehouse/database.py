"""Own the DuckDB connection and create cursors for individual transactions.

Import WarehouseDatabase, transaction from repositories.warehouse.database. Obtain the repository through its dependency provider.

Class:
    WarehouseDatabase: Own the DuckDB connection and create cursors for individual transactions.

Method:
    transaction(connection) (Iterator): Commit on success and roll back on failure, exiting if the outcome is uncertain.

Var:
    logger (Logger): Logger for events emitted by this module.

Example:
    >>> from repositories.warehouse.database import WarehouseDatabase
    >>> callable(WarehouseDatabase.close)
    True
"""

import duckdb
import logging
import os
from contextlib import contextmanager

from repositories.warehouse.abstraction import IWarehouseRepository

logger = logging.getLogger("warehouse")


@contextmanager
def transaction(connection):
    """Commit on success and roll back on failure, exiting if the outcome is uncertain.

    Args:
        connection (Connection): Open database connection for this unit of work.

    Returns:
        Iterator: Values yielded during transaction.

    Raises:
        None.
    """
    last = "ROLLBACK"
    try:
        connection.execute("BEGIN")
        yield
        last = "COMMIT"
    finally:
        try:
            connection.execute(last)
        except BaseException:
            # DuckDB can now serve rows it never stored, and corrupt the file when it closes. The file and its log are
            # still sound, so leave without closing. An interrupt counts too: it can hide the failure, and a pending
            # one is raised on entering the next function, so the exit has to stay in this finally.
            try:
                logger.critical(
                    "%s failed; exiting with status 70 so the next start recovers",
                    last,
                    exc_info=True,
                )
            finally:
                os._exit(70)


class WarehouseDatabase(IWarehouseRepository):
    """Own the DuckDB connection and create cursors for individual transactions.

    Attributes:
        database (Any): Database used by this operation.

    Methods:
        close() (None): Release the owner connection after database work has stopped.
        connection() (DuckDBPyConnection): Create a cursor on the warehouse owner connection.
        write() (Iterator): Open a cursor and manage a write transaction for the caller.
        initialize(scale) (str): Initialize the source and catalog in one write transaction.
        checkpoint() (None): Flush committed database changes to disk.

    Example:
        >>> from repositories.warehouse.database import WarehouseDatabase
        >>> callable(WarehouseDatabase.close)
        True
    """

    def __init__(self, path):
        """Initialize WarehouseDatabase with path.

        Args:
            path (str | Path): Location of the target resource.

        Returns:
            None.

        Raises:
            None.
        """
        self.database = duckdb.connect(path, config={"threads": 2})

    def close(self):
        """Release the owner connection after database work has stopped.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.database.close()

    def connection(self):
        """Create a cursor on the warehouse owner connection.

        Args:
            None.

        Returns:
            DuckDBPyConnection: Connection result for WarehouseDatabase.

        Raises:
            None.
        """
        return self.database.cursor()

    @contextmanager
    def write(self):
        """Open a cursor and manage a write transaction for the caller.

        Args:
            None.

        Returns:
            Iterator: Values yielded during write.

        Raises:
            None.
        """
        with self.connection() as connection, transaction(connection):
            yield connection

    def initialize(self, scale):
        """Initialize the source and catalog in one write transaction.

        Args:
            scale (float): TPC-H data generation scale factor.

        Returns:
            str: Initialize result for WarehouseDatabase.

        Raises:
            None.
        """
        from migrations.warehouse import initialize

        with self.write() as connection:
            return initialize(connection, scale)

    def checkpoint(self):
        """Flush committed database changes to disk.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.connection() as connection:
            connection.execute("CHECKPOINT")

"""Own the DuckDB connection and create cursors for individual transactions.

Import WarehouseDatabase, transaction from repositories.warehouse.database. Obtain the repository through its dependency provider.

Class:
    WarehouseDatabase: Own the DuckDB connection and create cursors for individual transactions.

Method:
    transaction(connection) (Iterator): Commit on success and roll back on failure, exiting if the outcome is uncertain.

Var:
    measure (Callable): Record time spent acquiring a cursor.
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

from dependencies.utility import UtilityDependency
from repositories.warehouse.abstraction import IWarehouseRepository

logger = logging.getLogger("warehouse")
measure = UtilityDependency("measure").get()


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
        read_cache (LocalCacheUtility): Bounded immutable results for this database only.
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

    def __init__(self, path, *, read_only=False):
        """Initialize WarehouseDatabase with path.

        Args:
            path (str | Path): Location of the target resource.
            read_only (bool): Open an existing, offline warehouse without changing it.

        Returns:
            None.

        Raises:
            None.
        """
        self.read_cache = UtilityDependency("local_cache")(seconds=60, maximum=128)
        config = {"threads": 2}
        if read_only:
            config["access_mode"] = "READ_ONLY"
        self.database = duckdb.connect(path, config=config)

    def close(self):
        """Release the owner connection after database work has stopped.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.read_cache.clear()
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
        with measure("db_checkout"):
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

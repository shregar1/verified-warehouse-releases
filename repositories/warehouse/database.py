import duckdb
import logging
import os
from contextlib import contextmanager

from repositories.warehouse.abstraction import IWarehouseRepository

logger = logging.getLogger("warehouse")


@contextmanager
def transaction(connection):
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
    """Own the single DuckDB file lock and issue one cursor per unit of work."""

    def __init__(self, path):
        self.database = duckdb.connect(path, config={"threads": 2})

    def close(self):
        self.database.close()

    def connection(self):
        return self.database.cursor()

    @contextmanager
    def write(self):
        with self.connection() as connection, transaction(connection):
            yield connection

    def initialize(self, scale):
        from migrations.warehouse import initialize

        with self.write() as connection:
            return initialize(connection, scale)

    def checkpoint(self):
        with self.connection() as connection:
            connection.execute("CHECKPOINT")

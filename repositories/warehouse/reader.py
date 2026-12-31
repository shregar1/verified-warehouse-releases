"""Read product samples and counts from one pinned warehouse release.

Import Reader from repositories.warehouse.reader. Obtain the repository through its dependency provider.

Class:
    Reader: Read product samples and counts from one pinned warehouse release.

Method:
    None.

Var:
    stage (Callable): Decorator that records start, completion and failure events.
    measure (Callable): Time database queries and exports.
    logger (Logger): Logger for events emitted by this module.

Example:
    >>> from repositories.warehouse.reader import Reader
    >>> from inspect import signature
    >>> 'product' in signature(Reader.count).parameters
    True
"""

import logging

from dependencies.utility import UtilityDependency
from repositories.warehouse.abstraction import IWarehouseRepository

stage = UtilityDependency("stage").get()
measure = UtilityDependency("measure").get()


logger = logging.getLogger("warehouse")


class Reader(IWarehouseRepository):
    """Read product samples and counts from one pinned warehouse release.

    Attributes:
        warehouse (WarehouseDatabase): Owner of the warehouse connection and cache.
        release (Release): Published snapshot used for this operation.

    Methods:
        count(product) (int): Count rows in the pinned product table.
        export(product, destination) (int): Stream business columns into an operator-owned file.
        sample(product) (list[tuple]): Read a bounded sample using the pinned release’s product schema.

    Example:
        >>> from repositories.warehouse.reader import Reader
        >>> from inspect import signature
        >>> 'product' in signature(Reader.count).parameters
        True
    """

    def __init__(self, warehouse, release):
        """Initialize Reader with warehouse, release.

        Args:
            warehouse (WarehouseDatabase): Owner of the warehouse connection and cache.
            release (Release): Published snapshot used for this operation.

        Returns:
            None.

        Raises:
            None.
        """
        self.warehouse = warehouse
        self.release = release

    def count(self, product):
        """Count rows in the pinned product table.

        Args:
            product (Any): Product to build, verify or read.

        Returns:
            int: Count result for Reader.

        Raises:
            None.
        """
        key = (product, self.release.artifacts[product], "count")
        return self.warehouse.read_cache.get(
            key, lambda: self._read(product, "SELECT count(*) FROM {}")[0][0]
        )

    def sample(self, product):
        """Read a bounded sample using the pinned release’s product schema.

        Args:
            product (Any): Product to build, verify or read.

        Returns:
            list[tuple]: Sample result for Reader.

        Raises:
            None.
        """
        from migrations.records import BUSINESS

        key = (product, self.release.artifacts[product], "sample")
        rows = self.warehouse.read_cache.get(
            key, lambda: tuple(self._read(product, f"SELECT {BUSINESS} FROM {{}} ORDER BY ALL LIMIT 3"))
        )
        return list(rows)

    def export(self, product, destination):
        """Stream the pinned table directly from DuckDB without materializing Python rows.

        Args:
            product (str): A published product name from this reader's release.
            destination (str | Path): New local JSON, CSV or Parquet file.

        Returns:
            int: Number of rows written by the native copy operation.

        Raises:
            KeyError: Product missing from the pinned manifest.
            FileExistsError: The destination already exists.
            ValueError: The requested output format is unsupported.
        """
        from migrations.records import BUSINESS

        table = self.release.artifacts[product]
        formats = {
            ".csv": "CSV, HEADER true",
            ".json": "JSON, ARRAY true",
            ".parquet": "PARQUET, ROW_GROUP_SIZE 8192",
        }
        writer = UtilityDependency("export").get()
        with measure("export"), writer.destination(destination) as staging:
            # Only the validated manifest supplies the identifier. Bind the user path.
            sql = f"COPY (SELECT {BUSINESS} FROM {table}) TO ? (FORMAT {formats[staging.suffix]})"
            with self.warehouse.connection() as connection, measure("db_query"):
                return connection.execute(sql, [str(staging)]).fetchone()[0]

    @stage(logger, "read")
    def _read(self, product, query):
        """Execute a read against the table pinned for the selected product.

        Args:
            product (Any): Product to build, verify or read.
            query (Any): Query.

        Returns:
            Any: Read result for Reader.

        Raises:
            None.
        """
        table = self.release.artifacts[product]
        with self.warehouse.connection() as connection, measure("db_query"):
            return connection.execute(query.format(table)).fetchall()

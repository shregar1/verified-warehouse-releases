"""Read product samples and counts from one pinned warehouse release.

Import Reader from repositories.warehouse.reader. Obtain the repository through its dependency provider.

Class:
    Reader: Read product samples and counts from one pinned warehouse release.

Method:
    None.

Var:
    stage (Callable): Decorator that records start, completion and failure events.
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


logger = logging.getLogger("warehouse")


class Reader(IWarehouseRepository):
    """Read product samples and counts from one pinned warehouse release.

    Attributes:
        warehouse (Warehouse): Owner of the warehouse connection and publication state.
        release (Release): Published snapshot used for this operation.

    Methods:
        count(product) (int): Count rows in the pinned product table.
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
            warehouse (Warehouse): Owner of the warehouse connection and publication state.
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
        return self._read(product, "SELECT count(*) FROM {}")[0][0]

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

        return self._read(product, f"SELECT {BUSINESS} FROM {{}} ORDER BY ALL LIMIT 3")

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
        with self.warehouse.connection() as connection:
            return connection.execute(query.format(table)).fetchall()

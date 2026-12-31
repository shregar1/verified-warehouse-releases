"""Configure process logging and application startup.

Import configure_logging, bootstrap from startup.

Class:
    None.

Method:
    configure_logging() (None): Configure logging.
    bootstrap(warehouse) (None): Bootstrap startup.

Var:
    None.

Example:
    >>> from startup import configure_logging
    >>> callable(configure_logging)
    True
"""

import logging
import os
import time
from functools import lru_cache
from pathlib import Path

from abstractions.abstraction import ILayer, configure_layer_logging
from dependencies.utility import UtilityDependency


class _ServiceFormatter(logging.Formatter):
    """Reuse the local timestamp prefix across records in the same second.

    Attributes:
        None.

    Methods:
        formatTime(record, datefmt=None) (str): Format a record with its original millisecond precision.

    Example:
        None.
    """

    @staticmethod
    @lru_cache(maxsize=4)
    def _prefix(second):
        """Render the local date and time once per second.

        Args:
            second (int): Whole Unix timestamp.

        Returns:
            str: Local timestamp through the seconds field.

        Raises:
            None.
        """
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(second))

    def formatTime(self, record, datefmt=None):
        """Format a record with its original millisecond precision.

        Args:
            record (LogRecord): Event carrying its creation time.
            datefmt (str | None): Optional custom date format.

        Returns:
            str: Timestamp in the existing service log format.

        Raises:
            None.
        """
        if datefmt:
            return super().formatTime(record, datefmt)
        return self.default_msec_format % (self._prefix(int(record.created)), record.msecs)


def configure_logging():
    """Configure logging.

    Args:
        None.

    Returns:
        None.

    Raises:
        None.
    """
    configure_layer_logging(direct_steps=True)

    # Uvicorn would otherwise log a second traceback containing arbitrary exception text.
    def redact_exception(record):
        """Redact exception.

        Args:
            record (Any): Record.

        Returns:
            bool: Whether the redact exception check succeeds.

        Raises:
            None.
        """
        if record.exc_info:
            record.exc_info = None
            record.exc_text = None
        return True

    logging.getLogger("uvicorn.error").addFilter(redact_exception)
    target = os.getenv("WAREHOUSE_SERVICE_LOG")
    handler = UtilityDependency("private_log")(Path(target)) if target else logging.StreamHandler()
    handler.addFilter(UtilityDependency("request_filter")())
    handler.setFormatter(_ServiceFormatter(
        "%(asctime)s %(levelname)s %(name)s urn=%(urn)s reference_urn=%(reference_urn)s idempotency_key=%(idempotency_key)s device_fingerprint=%(device_fingerprint)s user_urn=%(user_urn)s user_type_code=%(user_type_code)s tenant_urn=%(tenant_urn)s %(message)s"
    ))
    logging.basicConfig(level=logging.INFO, handlers=[handler])


@ILayer.step(__name__, "startup.bootstrap")
def bootstrap(warehouse):
    """Bootstrap startup.

    Args:
        warehouse (Warehouse): Owner of the warehouse connection and publication state.

    Returns:
        None.

    Raises:
        None.
    """
    if warehouse.active().id is None:
        warehouse.prune()  # or a first build that dies on every start fills the disk
        logging.info("No release yet: building and publishing all products.")
        warehouse.publish(warehouse.build(warehouse.active(), ()))

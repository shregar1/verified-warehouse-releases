"""Shared request logging for standard Python loggers.

Import RequestFilter from utilities.tracing.

Class:
    RequestFilter: Define request filter behavior for logging.Filter.

Method:
    stage(logger, operation) (Any): Stage tracing.

Var:
    None.

Example:
    >>> from utilities.tracing import RequestFilter
    >>> from inspect import signature
    >>> 'record' in signature(RequestFilter.filter).parameters
    True
"""
import logging

from abstractions.abstraction import LOG_FIELDS, log_fields
from utilities.abstraction import IUtility


class RequestFilter(logging.Filter, IUtility):
    """Define request filter behavior for logging.Filter.

    Attributes:
        None.

    Methods:
        filter(record) (bool): Filter request filter.

    Example:
        >>> from utilities.tracing import RequestFilter
        >>> from inspect import signature
        >>> 'record' in signature(RequestFilter.filter).parameters
        True
    """

    def filter(self, record):
        """Filter request filter.

        Args:
            record (Any): Record.

        Returns:
            bool: Whether the filter check succeeds.

        Raises:
            None.
        """
        if not all(name in record.__dict__ for name in LOG_FIELDS):
            for name, value in log_fields().items():
                record.__dict__.setdefault(name, value)
        return True


def stage(logger, operation):
    """Stage tracing.

    Args:
        logger (Logger): Logger for events emitted by this module.
        operation (Any): Operation.

    Returns:
        Any: Stage result.

    Raises:
        None.
    """
    return IUtility.step(logger.name, operation)

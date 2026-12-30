"""Shared request logging for standard Python loggers."""
import logging

from abstractions.abstraction import log_fields
from utilities.abstraction import IUtility


class RequestFilter(logging.Filter, IUtility):
    def filter(self, record):
        for name, value in log_fields().items():
            record.__dict__.setdefault(name, value)
        return True


def stage(logger, operation):
    return IUtility.step(logger.name, operation)

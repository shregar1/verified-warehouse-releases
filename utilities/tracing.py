"""Request correlation and timing. Only pass static operation names to stage."""

import logging
from contextlib import contextmanager
from contextvars import ContextVar
from time import monotonic

request_id = ContextVar("request_id", default="-")


class RequestFilter(logging.Filter):
    def filter(self, record):
        record.request_id = request_id.get()
        return True


@contextmanager
def stage(logger, operation):
    start = monotonic()
    outcome = "interrupted"
    try:
        yield
        outcome = "ok"
    except Exception as error:
        outcome = type(error).__name__
        raise
    finally:
        logger.log(
            logging.INFO if outcome == "ok" else logging.WARNING,
            "stage=%s outcome=%s elapsed_ms=%.1f",
            operation,
            outcome,
            (monotonic() - start) * 1000,
        )

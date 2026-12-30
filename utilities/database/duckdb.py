import logging
import os
from contextlib import contextmanager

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
                    "%s failed; exiting with status 70 so the next start recovers", last, exc_info=True
                )
            finally:
                os._exit(70)

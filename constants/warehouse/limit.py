from typing import Final

from constants.abstraction import IConstant


class WarehouseLimit(IConstant):
    # A product read that runs longer is interrupted and answered 503 WAREHOUSE_BUSY.
    READ_TIMEOUT_SECONDS: Final[int] = 30
    # The rows of one product read, and how far into a product reads go: offset plus limit.
    READ_ROWS_DEFAULT: Final[int] = 100
    READ_ROWS_MAX: Final[int] = 1_000
    READ_WINDOW_MAX: Final[int] = 10_000
    # How far the run list pages back, and how many finished runs the journal keeps.
    RUN_LIST_OFFSET_MAX: Final[int] = 10_000
    JOURNAL_RUNS_KEPT: Final[int] = 10_000
    # One run request names at most this many products.
    RUN_PRODUCTS_MAX: Final[int] = 32
    # How long a request may wait for a run to end, and how many requests may wait at once.
    RUN_WAIT_SECONDS_MAX: Final[int] = 25
    RUN_WAITERS_MAX: Final[int] = 64
    # The longest detail a failed run records.
    RUN_DETAIL_CHARACTERS_MAX: Final[int] = 500
    # The lease of a MotherDuck database: how often its holder renews it, and when it is stale.
    LEASE_HEARTBEAT_SECONDS: Final[int] = 15
    LEASE_STALE_SECONDS: Final[int] = 60
    # How often the scheduler looks for maintenance that is due.
    SCHEDULER_TICK_SECONDS: Final[int] = 30
    # The most that Settings accepts.
    THREADS_MAX: Final[int] = 64
    BACKUP_KEEP_MAX: Final[int] = 30

    @property
    def entity(self) -> str:
        return "WarehouseLimit"

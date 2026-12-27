"""One process owns one DuckDB database and runs each unit of work on a pool thread, on a cursor of its own.

A transaction is one synchronous function on one thread. A caller that is cancelled or runs out of time
interrupts the running statement and waits for that thread, so no work goes on unseen. Whether it committed
is read from the database, never from the exception. A commit that raises, or an engine that reports an
internal or fatal error, ends the process with status 70 without closing the database: a close could write
the damage into the file, and the next start recovers from the log."""

import asyncio
import fcntl
import logging
import os
import re
import threading
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from enum import StrEnum
from types import MappingProxyType
from typing import Any, Final, NamedTuple, NoReturn, TypeVar

import duckdb

from utilities.database.abstraction import IDatabaseUtility


class Lane(StrEnum):
    """The pools that run database work. Each value names its threads."""

    READ = "wh-read"
    WORK = "wh-work"
    CONTROL = "wh-control"
    MAINTENANCE = "wh-maint"


# The threads that run the units of each lane. The read lane has one more, which only ping() uses.
LANE_THREADS: Final[Mapping[Lane, int]] = MappingProxyType(
    {Lane.READ: 3, Lane.WORK: 2, Lane.CONTROL: 1, Lane.MAINTENANCE: 1}
)
# How many reads may wait for a thread; one more is refused.
READ_BACKLOG: Final[int] = 32
# The exit status after a COMMIT that raised, or an engine that invalidated itself.
ENGINE_FAILED_STATUS: Final[int] = 70
MOTHERDUCK_PREFIX: Final[str] = "md:"
LOGGER_NAME: Final[str] = "warehouse"

# Part of the message of the IOException that DuckDB raises while another process holds the file.
_LOCK_CONFLICT: Final[str] = "Could not set lock on file"
_ENGINE_FAILURES: Final = (duckdb.InternalException, duckdb.FatalException)
# In the message of a commit that failed, after COMMIT and after a statement that commits by itself.
_FAILED_COMMIT: Final[str] = "Failed to commit"
# DuckDB rewrites COPY FROM DATABASE, however it is spelled, into one or two statements of this form.
_NAME: Final[str] = r'"(?:[^"]|"")*"|[^\s"]+'
_DATABASE_COPY: Final[re.Pattern[str]] = re.compile(
    rf"\s*COPY FROM DATABASE (?:{_NAME}) TO (?P<target>{_NAME}) \((?:SCHEMA|DATA)\);?\s*"
)
# DuckDB answers the COMMIT of a transaction that it has aborted without an error and discards its writes,
# while it refuses any other statement there. So one is sent before the COMMIT.
_BEFORE_COMMIT: Final[str] = "SELECT 'before commit'"
# An interrupt that lands just before a statement starts is lost, so a caller that gave up sends it again.
_INTERRUPT_AGAIN_SECONDS: Final[float] = 0.05

Parameters = Sequence[Any] | Mapping[str, Any]
T = TypeVar("T")


def _unquoted(name: str) -> str:
    """The name that an identifier in a statement stands for."""
    return name[1:-1].replace('""', '"') if name.startswith('"') else name


class DatabaseBusyError(RuntimeError):
    """Too many reads already run or wait."""


class DatabaseOwnedError(RuntimeError):
    """Another process owns the database."""


class DatabaseSizes(NamedTuple):
    """Bytes on disk. A MotherDuck database has no local file, log or volume."""

    database_bytes: int
    wal_bytes: int | None
    disk_free_bytes: int | None


class DuckDBSession:
    """The cursor of one unit of work, used only on the pool thread that runs the unit.

    Every method fetches all rows, because a half-read result stalls the next commit that checkpoints, and
    first checks that the caller still waits. An internal or fatal engine error ends the process, and so
    does a failed commit of its database."""

    def __init__(self, end_process: Callable[[str, BaseException], NoReturn], database_name: str) -> None:
        self._end_process = end_process
        self._database_name = database_name  # What DuckDB calls the database of the process.
        self._lock = threading.Lock()
        self._cursor: duckdb.DuckDBPyConnection | None = None
        self._cancelled = False
        self._interruptible = True

    def rows(self, sql: str, parameters: Parameters | None = None) -> list[tuple[Any, ...]]:
        """Run a statement and return all its rows."""
        self._check()
        return self._run(sql, parameters)

    def one(self, sql: str, parameters: Parameters | None = None) -> tuple[Any, ...] | None:
        """The only row of a query, or None when it has none. More than one row is an error."""
        rows = self.rows(sql, parameters)
        if len(rows) > 1:
            raise RuntimeError(f"Expected at most one row, not {len(rows)}")
        return rows[0] if rows else None

    def affected(self, sql: str, parameters: Parameters | None = None) -> int:
        """Run an INSERT, UPDATE, DELETE or CREATE TABLE AS and return how many rows it wrote."""
        match self.rows(sql, parameters):
            case [(int(count),)]:
                return count
        raise RuntimeError("The statement reports no row count")

    def execute(self, sql: str, parameters: Parameters | None = None) -> None:
        """Run a statement, or several in one string, and discard the result."""
        self.rows(sql, parameters)

    def _run(self, sql: str, parameters: Parameters | None = None) -> list[tuple[Any, ...]]:
        try:
            return self._cursor.execute(sql, parameters).fetchall()
        except _ENGINE_FAILURES as error:
            self._end_process("A statement raised an engine error", error)
        except duckdb.TransactionException as error:
            # A failed commit of a copy into another database fails that copy alone. Any other failed
            # commit is one of the database of the process.
            if _FAILED_COMMIT in str(error) and not self._copies_elsewhere(sql):
                self._end_process("A COMMIT raised", error)
            raise

    def _copies_elsewhere(self, sql: str) -> bool:
        """Whether every statement of sql is a copy into a database other than the one of the process."""
        statements = self._cursor.extract_statements(sql)
        copies = [_DATABASE_COPY.fullmatch(statement.query) for statement in statements]
        own = self._database_name.casefold()  # DuckDB ignores the case of names.
        return bool(copies) and all(
            copy is not None and _unquoted(copy["target"]).casefold() != own for copy in copies
        )

    def _check(self) -> None:
        if self._cancelled:
            raise duckdb.InterruptException("The caller no longer waits for this work")

    def _attach(self, cursor: duckdb.DuckDBPyConnection) -> None:
        with self._lock:
            self._cursor = cursor

    def _detach(self) -> None:
        with self._lock:
            self._cursor = None

    def _interrupt(self) -> None:
        """Stop the running statement and refuse the next ones, unless the transaction is ending."""
        with self._lock:
            self._cancelled = True
            if self._interruptible and self._cursor is not None:
                self._cursor.interrupt()

    def _shield(self) -> None:
        """Let no interrupt reach what follows, which ends the transaction."""
        with self._lock:
            self._interruptible = False


class DuckDBDatabaseUtility(IDatabaseUtility):
    """The one connection of the process to a DuckDB file, or to a MotherDuck database named md:<name>.

    connect() takes the sidecar lock <database>.lock beside a file, which keeps a second process out even
    when file handling has dropped DuckDB's own lock. Nothing here opens the database file itself: closing
    any descriptor on it drops that lock."""

    def __init__(
        self,
        database: str | os.PathLike[str],
        threads: int = 2,
        memory_limit: str = "",
        read_only: bool = False,
        *args: Any,
        **kwargs: Any,
    ) -> None:
        super().__init__(*args, **kwargs)
        self.database = os.fspath(database)  # None, or anything else that is no path, raises TypeError.
        self.threads = threads
        self.memory_limit = memory_limit  # Empty leaves the engine's default.
        self.read_only = read_only
        self._root: duckdb.DuckDBPyConnection | None = None
        self._database_name = ""
        self._lock_descriptor: int | None = None
        self._executors: dict[Lane, ThreadPoolExecutor] = {}
        self._probe: ThreadPoolExecutor | None = None
        self._accepting = False
        self._reads = 0
        self._reads_lock = threading.Lock()
        self._cursor_lock = threading.Lock()
        self._close_lock = threading.Lock()

    @property
    def is_motherduck(self) -> bool:
        return self.database.startswith(MOTHERDUCK_PREFIX)

    async def connect(self) -> None:
        """Take the sidecar lock and open the database. Raises DatabaseOwnedError while another process
        owns it. A failed open leaves nothing open or locked."""
        if self._executors:
            raise RuntimeError("The database is already connected")
        self._executors = {
            lane: ThreadPoolExecutor(LANE_THREADS[lane], thread_name_prefix=lane.value) for lane in Lane
        }
        self._probe = ThreadPoolExecutor(1, thread_name_prefix=f"{Lane.READ.value}-probe")
        try:
            await asyncio.wrap_future(self._executors[Lane.CONTROL].submit(self._open))
        except BaseException:
            await self.disconnect()
            raise
        self._accepting = True

    async def disconnect(self) -> None:
        """Refuse new work, wait for the work in progress, close the database and release its lock."""
        self._accepting = False
        await asyncio.to_thread(self._close)

    async def lock_down(self, directories: Sequence[str | os.PathLike[str]]) -> None:
        """Let the engine use files only under the database's directory, its temporary directory and
        `directories`, disable other external access and freeze the settings.

        No extension can be loaded afterwards, so generate source data first."""
        if self.is_motherduck:
            raise RuntimeError("A MotherDuck database cannot be locked down")
        # DuckDB compares paths as text, so a directory reached through a symlink is allowed under both
        # of its names.
        named = [os.path.dirname(os.path.abspath(self.database)), *map(os.path.abspath, directories)]
        allowed = {*named, *map(os.path.realpath, named)}

        def freeze(session: DuckDBSession) -> None:
            (temporary,) = session.one("SELECT current_setting('temp_directory')")
            session.execute("SET allowed_directories = ?", [sorted({*allowed, temporary})])
            session.execute("SET enable_external_access = false")
            session.execute("SET lock_configuration = true")

        await self.autocommit(Lane.CONTROL, freeze)

    async def transaction(
        self,
        lane: Lane,
        work: Callable[[DuckDBSession], T],
        *,
        timeout: float | None = None,
        after_commit: Callable[[], object] | None = None,
    ) -> T:
        """Run work(session) in one transaction on a thread of `lane` and commit it; after_commit() then
        runs on the same thread. Whatever is raised before the COMMIT rolls the transaction back and
        reaches the caller unchanged.

        Work that catches an error which made the engine abort the transaction gets TransactionException
        here instead of a commit.

        `timeout` counts from when the work starts on its thread, and raises TimeoutError. A caller that is
        cancelled or out of time interrupts the work, unless it is committing, waits for the thread and
        only then raises."""

        def unit(session: DuckDBSession) -> T:
            try:
                session.execute("BEGIN")
                result = work(session)
                self._commit(session)
            except BaseException:
                self._rollback(session)
                raise
            if after_commit is not None:
                after_commit()
            return result

        return await self._submit(lane, unit, timeout)

    async def read(
        self,
        work: Callable[[DuckDBSession], T],
        *,
        lane: Lane = Lane.READ,
        timeout: float | None = None,
    ) -> T:
        """Run work(session) in one transaction that is always rolled back, by default on the read lane,
        where three reads run at once and READ_BACKLOG more wait before DatabaseBusyError."""

        def unit(session: DuckDBSession) -> T:
            session.execute("BEGIN")
            return work(session)

        return await self._submit(lane, self._rolled_back(unit), timeout)

    async def autocommit(
        self, lane: Lane, work: Callable[[DuckDBSession], T], *, timeout: float | None = None
    ) -> T:
        """Run work(session) outside a transaction, where each statement commits by itself: for CHECKPOINT,
        which refuses to run inside one with changes, and for ATTACH, COPY FROM DATABASE, DETACH and SET.
        Rows of the catalog are written with transaction().

        A unit whose caller gave up refuses its remaining statements, those of a finally block too. Clean
        up in a call of its own, in the caller's finally: DETACH DATABASE IF EXISTS backup_target."""
        return await self._submit(lane, self._rolled_back(work), timeout)

    async def ping(self) -> None:
        """SELECT 1 on the thread that only this uses, so that a full read lane cannot delay it. A caller
        that is cancelled, by a readiness budget for one, does not wait for the thread."""
        if not self._accepting:
            raise RuntimeError("The database is not connected")
        session = DuckDBSession(self._end_process, self._database_name)
        unit = self._rolled_back(lambda probe: probe.execute("SELECT 1"))
        pending = self._probe.submit(self._outcome, session, unit)
        try:
            _, error = await asyncio.wrap_future(pending)
        except asyncio.CancelledError:
            session._interrupt()
            raise
        if error is not None:
            raise error

    async def sizes(self) -> DatabaseSizes:
        """The bytes of the database and its write-ahead log, and the free bytes of their volume."""
        if self.is_motherduck:
            blocks = await self.read(
                lambda session: session.one(
                    "SELECT block_size, total_blocks FROM pragma_database_size() "
                    "WHERE database_name = current_database()"
                ),
                lane=Lane.MAINTENANCE,
            )
            return DatabaseSizes(blocks[0] * blocks[1], None, None)
        # stat alone, which never opens the file and so cannot drop DuckDB's lock.
        path = os.path.abspath(self.database)
        try:
            wal = os.stat(f"{path}.wal").st_size
        except FileNotFoundError:
            wal = 0
        volume = os.statvfs(os.path.dirname(os.path.realpath(path)))
        return DatabaseSizes(os.stat(path).st_size, wal, volume.f_bavail * volume.f_frsize)

    @property
    def entity(self) -> str:
        return type(self).__name__

    # Runs on the control thread.
    def _open(self) -> None:
        if not self.is_motherduck:
            self._take_lock()
        try:
            self._root = duckdb.connect(self.database, read_only=self.read_only, config=self._config())
        except duckdb.IOException as error:
            if _LOCK_CONFLICT in str(error):
                raise DatabaseOwnedError(f"Another process holds {self.database}") from error
            raise
        # Fetched to the end: a half-read result would leave a transaction open and refuse CHECKPOINT.
        ((self._database_name,),) = self._root.execute("SELECT current_database()").fetchall()

    def _config(self) -> dict[str, Any]:
        config: dict[str, Any] = {"threads": self.threads, "python_enable_replacements": False}
        if self.memory_limit:
            config["memory_limit"] = self.memory_limit
        if not self.is_motherduck:
            # The engine never downloads code on its own. Source generation installs its extension itself.
            config["autoinstall_known_extensions"] = False
        return config

    def _take_lock(self) -> None:
        path = os.path.realpath(self.database)
        if not self.read_only:
            os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            # A reader creates nothing and shares the lock with other readers; an owner holds it alone.
            flags = os.O_RDONLY if self.read_only else os.O_RDWR | os.O_CREAT
            descriptor = os.open(f"{path}.lock", flags, 0o600)
        except FileNotFoundError:
            if self.read_only:
                return  # No owner has used this file, so there is no lock to respect.
            raise
        try:
            fcntl.flock(descriptor, (fcntl.LOCK_SH if self.read_only else fcntl.LOCK_EX) | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(descriptor)
            raise DatabaseOwnedError(f"Another process holds the lock of {self.database}") from None
        except BaseException:
            os.close(descriptor)
            raise
        self._lock_descriptor = descriptor

    # Runs on a thread of its own, so that waiting for the lanes does not block the event loop.
    def _close(self) -> None:
        with self._close_lock:
            executors = [*self._executors.values(), *([self._probe] if self._probe else [])]
            for executor in executors:
                executor.shutdown(wait=True)
            try:
                if self._root is not None:
                    self._root.close()
            finally:
                self._root = None
                if self._lock_descriptor is not None:
                    os.close(self._lock_descriptor)
                    self._lock_descriptor = None
                self._executors, self._probe = {}, None

    async def _submit(self, lane: Lane, unit: Callable[[DuckDBSession], T], timeout: float | None) -> T:
        if not self._accepting:
            raise RuntimeError("The database is not connected")
        session = DuckDBSession(self._end_process, self._database_name)
        loop = asyncio.get_running_loop()
        started = loop.create_future()

        def run() -> tuple[T | None, BaseException | None]:
            loop.call_soon_threadsafe(lambda: started.done() or started.set_result(None))
            return self._outcome(session, unit)

        pending = self._schedule(lane, run)
        waiting = asyncio.wrap_future(pending)
        try:
            await asyncio.wait((started, waiting), return_when=asyncio.FIRST_COMPLETED)
            done, _ = await asyncio.wait((waiting,), timeout=timeout)
        except asyncio.CancelledError:
            await self._abandon(session, pending, waiting)
            raise
        if not done:
            await self._abandon(session, pending, waiting)
            raise TimeoutError(f"The work did not end within {timeout} seconds")
        result, error = waiting.result()
        if error is not None:
            raise error
        return result

    def _schedule(self, lane: Lane, run: Callable[[], T]) -> "Future[T]":
        if lane is not Lane.READ:
            return self._executors[lane].submit(run)
        with self._reads_lock:
            if self._reads >= LANE_THREADS[Lane.READ] + READ_BACKLOG:
                raise DatabaseBusyError(f"{self._reads} reads already run or wait")
            self._reads += 1
        pending = self._executors[lane].submit(run)
        # Also called when the read is cancelled before it starts.
        pending.add_done_callback(self._read_ended)
        return pending

    def _read_ended(self, _: Future) -> None:
        with self._reads_lock:
            self._reads -= 1

    async def _abandon(self, session: DuckDBSession, pending: Future, waiting: asyncio.Future) -> None:
        """Interrupt the work and wait until its thread is done, however often the caller is cancelled."""
        if pending.cancel():
            return  # It never started.
        cancelled = None
        while not waiting.done():
            session._interrupt()
            try:
                await asyncio.wait((waiting,), timeout=_INTERRUPT_AGAIN_SECONDS)
            except asyncio.CancelledError as error:
                cancelled = error
        if cancelled is not None:
            raise cancelled

    def _outcome(
        self, session: DuckDBSession, unit: Callable[[DuckDBSession], T]
    ) -> tuple[T | None, BaseException | None]:
        """Run unit on this pool thread with a cursor of its own, closed on the same thread, and report what
        happened as a value, so that the caller can raise exactly what was raised."""
        try:
            with self._cursor_lock:
                cursor = self._root.cursor()
            session._attach(cursor)
            try:
                return unit(session), None
            finally:
                session._detach()
                with suppress(duckdb.Error):
                    cursor.close()
        except _ENGINE_FAILURES as error:
            self._end_process("The engine failed", error)
        except BaseException as error:  # noqa: BLE001 - raised again, unchanged, in the caller
            return None, error

    def _rolled_back(self, work: Callable[[DuckDBSession], T]) -> Callable[[DuckDBSession], T]:
        def unit(session: DuckDBSession) -> T:
            try:
                return work(session)
            finally:
                self._rollback(session)

        return unit

    def _commit(self, session: DuckDBSession) -> None:
        """The only place that sends COMMIT, and the patch point of tests. Work whose caller gave up is
        not committed, nor is a transaction that the engine has aborted, and a COMMIT that has started is
        never interrupted."""
        session._shield()
        session._check()
        session._run(_BEFORE_COMMIT)  # Raises if an error that the work caught aborted the transaction.
        try:
            session._run("COMMIT")
        except BaseException as error:  # noqa: BLE001 - whatever it is, the outcome is unknown
            self._end_process("A COMMIT raised", error)

    def _rollback(self, session: DuckDBSession) -> None:
        # Sent even when no transaction can be open: after an interrupted BEGIN or COMMIT that no statement
        # follows, the file can stay locked after close. The first error is the one the caller gets.
        session._shield()
        with suppress(duckdb.Error):
            session._run("ROLLBACK")

    def _end_process(self, reason: str, error: BaseException) -> NoReturn:
        """Leave at once, without closing the database, so that the next start recovers from its log."""
        try:
            log = logging.getLogger(LOGGER_NAME)
            log.critical(
                "%s on %s; exiting with status %d without closing the database",
                reason,
                self.database,
                ENGINE_FAILED_STATUS,
                exc_info=error,
            )
            for handler in (*log.handlers, *logging.getLogger().handlers):
                handler.flush()
        finally:
            os._exit(ENGINE_FAILED_STATUS)

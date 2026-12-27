import ast
import asyncio
import os
import shutil
import subprocess
import sys
import threading
from importlib.util import find_spec
from pathlib import Path

import duckdb
import pytest
import pytest_asyncio

from constants.warehouse import ExitStatus
from utilities.database.duckdb import (
    ENGINE_FAILED_STATUS,
    LANE_THREADS,
    READ_BACKLOG,
    DatabaseBusyError,
    DatabaseOwnedError,
    DuckDBDatabaseUtility,
    DuckDBSession,
    Lane,
)

# Long enough to be interrupted, and bounded in case an interrupt is lost.
LONG_QUERY = "SELECT count(*) FROM range(50000) a, range(50000) b WHERE (a.range + b.range) % 7 = 3"
# Fails only after its first rows, which a statement that is not fetched to the end never reaches.
LATE_FAILURE = "SELECT CASE WHEN a = 500000 THEN error('late') ELSE a END FROM range(1000000) t(a)"
# Where the packages of this build live, for child processes.
ROOT = Path(find_spec("utilities").origin).parents[1]

# A process that owns the database and runs the given body; it prints "survived" if it gets to the end.
OWNER = """
import asyncio, logging, sys, threading
import duckdb
from utilities.database.duckdb import DuckDBDatabaseUtility, DuckDBSession, Lane

logging.basicConfig(format="%(levelname)s %(name)s %(message)s")


async def main(path):
    database = DuckDBDatabaseUtility(path)
    await database.connect()
{body}
    print("survived")


asyncio.run(main(sys.argv[1]))
"""

# Two transactions insert one key; the first to insert commits last, so its COMMIT raises.
COMMIT_FAILS = """
    await database.transaction(Lane.CONTROL, lambda s: s.execute("CREATE TABLE keyed (k INTEGER PRIMARY KEY)"))
    inserted, committed = threading.Event(), threading.Event()

    def first(session):
        session.execute("INSERT INTO keyed VALUES (1)")
        inserted.set()
        committed.wait(60)

    def second(session):
        inserted.wait(60)
        session.execute("INSERT INTO keyed VALUES (1)")

    await asyncio.gather(
        database.transaction(Lane.WORK, first),
        database.transaction(Lane.WORK, second, after_commit=committed.set),
    )
"""

# A statement outside a transaction commits by itself. Beside an open reader, the second UPDATE ... RETURNING
# of a keyed row fails to commit, and the work catches that.
AUTOCOMMIT_FAILS = """
    await database.transaction(Lane.CONTROL, lambda s: s.execute(
        "CREATE TABLE pointer (slot INTEGER PRIMARY KEY, release_id VARCHAR); "
        "INSERT INTO pointer VALUES (1, NULL)"
    ))
    reading, done = threading.Event(), threading.Event()

    def hold(session):
        session.rows("SELECT * FROM pointer")
        reading.set()
        done.wait(60)

    def write(session):
        for release in ("r1", "r2"):
            try:
                session.execute("UPDATE pointer SET release_id = ? WHERE slot = 1 RETURNING slot", [release])
            except duckdb.Error:
                pass

    reader = asyncio.create_task(database.read(hold))
    await asyncio.to_thread(reading.wait, 60)
    try:
        await database.autocommit(Lane.CONTROL, write)
    finally:
        done.set()
        await reader
"""

# A backup whose commit into the copy fails, on a file size limit of the process that stands in for a full
# volume. The database itself is not written by it, and works on.
BACKUP_FAILS = """
    import resource, signal

    await database.transaction(Lane.CONTROL, lambda s: s.execute(
        "CREATE TABLE t AS SELECT range AS a, md5(range::VARCHAR) AS b FROM range(60000)"
    ))
    await database.autocommit(Lane.MAINTENANCE, lambda s: s.execute("CHECKPOINT"))
    await database.autocommit(
        Lane.MAINTENANCE, lambda s: s.execute(f"ATTACH '{path}.copy' AS backup_target")
    )
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (40000, limits[1]))
    try:
        await database.autocommit(Lane.MAINTENANCE, lambda s: s.execute(sys.argv[2]))
    except duckdb.TransactionException as error:
        print(error)
    resource.setrlimit(resource.RLIMIT_FSIZE, limits)
    await database.autocommit(
        Lane.MAINTENANCE, lambda s: s.execute("DETACH DATABASE IF EXISTS backup_target")
    )
    await database.transaction(Lane.CONTROL, lambda s: s.execute("INSERT INTO t VALUES (-1, 'after')"))
"""

# The other direction: a copy into the database of the process whose commit fails, and the work catches that.
COPY_IN_FAILS = """
    import resource, signal

    with duckdb.connect(f"{path}.other") as other:
        other.execute(
            "CREATE TABLE incoming AS SELECT range AS a, md5(range::VARCHAR) AS b FROM range(60000)"
        )
    await database.autocommit(
        Lane.MAINTENANCE, lambda s: s.execute(f"ATTACH '{path}.other' AS other (READ_ONLY)")
    )
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    limits = resource.getrlimit(resource.RLIMIT_FSIZE)
    resource.setrlimit(resource.RLIMIT_FSIZE, (40000, limits[1]))

    def restore(session):
        session.execute("USE other")  # The database of the process is still the one it opened.
        try:
            session.execute(sys.argv[2])
        except duckdb.Error:
            pass

    await database.autocommit(Lane.MAINTENANCE, restore)
"""

# Two CHECKs that share a column make DuckDB 1.4.4 raise InternalException on a partial UPDATE.
ENGINE_FAILS = """
    statements = (
        "CREATE TABLE run (status VARCHAR, finished_at INTEGER, error_code VARCHAR, "
        "CHECK ((status = 'RUNNING') = (finished_at IS NULL)), "
        "CHECK ((status = 'FAILED') = (error_code IS NOT NULL)))",
        "INSERT INTO run VALUES ('FAILED', 1, 'INTERNAL')",
        "UPDATE run SET error_code = NULL",
    )
    for statement in statements:
        await database.transaction(Lane.CONTROL, lambda s: s.execute(statement))
"""

# An engine that reports an internal error from somewhere other than a statement of the session.
ENGINE_FAILS_ELSEWHERE = """
    def work(session):
        raise duckdb.InternalException("INTERNAL Error: injected")

    try:
        await database.transaction(Lane.WORK, work)
    except duckdb.InternalException:
        pass
"""

# Makes each statement of a session that reads `statement` raise `error`.
FAULTY = """
    class Stop(BaseException):
        pass

    class Faulty:
        def __init__(self, cursor):
            self.cursor = cursor

        def execute(self, sql, parameters=None):
            if sql == "{statement}":
                raise {error}
            return self.cursor.execute(sql, parameters)

    attach = DuckDBSession._attach
    DuckDBSession._attach = lambda session, cursor: attach(session, Faulty(cursor))
"""

# COMMIT raises what is no duckdb.Error and not even an Exception.
COMMIT_IS_STOPPED = (
    FAULTY.format(statement="COMMIT", error="Stop()")
    + """
    try:
        await database.transaction(Lane.WORK, lambda session: None)
    except Stop:
        pass
"""
)

# The ROLLBACK after failed work fails as an invalidated engine would.
ROLLBACK_FAILS = (
    FAULTY.format(statement="ROLLBACK", error="duckdb.FatalException('injected')")
    + """
    def work(session):
        raise ValueError("the work failed")

    try:
        await database.transaction(Lane.WORK, work)
    except ValueError:
        pass
"""
)

CONNECT = """
import asyncio, sys
from utilities.database.duckdb import DatabaseOwnedError, DuckDBDatabaseUtility


async def main(path, read_only):
    database = DuckDBDatabaseUtility(path, read_only=read_only)
    try:
        await database.connect()
    except DatabaseOwnedError as error:
        print(error)
        sys.exit(75)
    await database.disconnect()


asyncio.run(main(sys.argv[1], sys.argv[2:] == ["read-only"]))
"""

ENGINE_OPEN = """
import sys, duckdb
try:
    duckdb.connect(sys.argv[1], read_only=True).close()
    print("opened")
except duckdb.IOException:
    print("refused")
"""

BOTH_LOCKS = """
import fcntl, os, sys, duckdb
fcntl.flock(os.open(sys.argv[1] + ".lock", os.O_RDWR), fcntl.LOCK_EX | fcntl.LOCK_NB)
duckdb.connect(sys.argv[1]).close()
print("free")
"""

# Leaves a write-ahead log behind, as an owner that was killed does.
LEAVES_A_LOG = """
import os, sys, duckdb
connection = duckdb.connect(sys.argv[1])
connection.execute("CREATE TABLE t (a INTEGER)")
connection.execute("INSERT INTO t VALUES (1)")
os._exit(0)
"""

HOLD = """
import sys, duckdb
connection = duckdb.connect(sys.argv[1])
print("held", flush=True)
sys.stdin.readline()
"""


class Stop(BaseException):
    """A BaseException that is no Exception, as KeyboardInterrupt and CancelledError are."""


class Recorder:
    """What the sessions send to their cursors, with statements made to fail once or to pause."""

    def __init__(self):
        self.sent = []
        self.interrupts = 0
        self.faults = {}
        self.pauses = {}


class Spy:
    """A DuckDB connection or cursor that records each call of it and the thread that made it."""

    def __init__(self, target, name, calls):
        self.target, self.name, self.calls = target, name, calls

    def record(self, action):
        self.calls.append((self.name, action, threading.current_thread()))

    def cursor(self):
        self.record("cursor")
        return Spy(self.target.cursor(), object(), self.calls)

    def execute(self, sql, parameters=None):
        self.record("execute")
        return self.target.execute(sql, parameters)

    def close(self):
        self.record("close")
        self.target.close()


class RecordingCursor:
    def __init__(self, cursor, recorder):
        self.cursor, self.recorder = cursor, recorder

    def execute(self, sql, parameters=None):
        self.recorder.sent.append(sql)
        if sql in self.recorder.faults:
            raise self.recorder.faults.pop(sql)
        if sql in self.recorder.pauses:
            self.recorder.pauses[sql]()
        return self.cursor.execute(sql, parameters)

    def interrupt(self):
        self.recorder.interrupts += 1
        self.cursor.interrupt()


def environment(home):
    return {"HOME": str(home), "PATH": os.defpath, "PYTHONPATH": str(ROOT)}


def child(code, *arguments, directory):
    return subprocess.run(
        [sys.executable, "-c", code, *arguments],
        cwd=directory,
        env=environment(directory),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )


async def count(database):
    (total,) = await database.read(lambda session: session.one("SELECT count(*) FROM t"))
    return total


def insert(session):
    session.execute("INSERT INTO t VALUES (1)")


async def submit(database, method, work, **options):
    """Run work through transaction(), read() or autocommit()."""
    if method == "read":
        return await database.read(work, **options)
    lane = Lane.WORK if method == "transaction" else Lane.MAINTENANCE
    return await getattr(database, method)(lane, work, **options)


METHODS = ["transaction", "read", "autocommit"]


async def on_thread(event):
    """Wait, without blocking the loop, for a pool thread to set event."""
    assert await asyncio.to_thread(event.wait, 60)


async def started_before_the_time_counts(started):
    """Submit the unit of the task just created and hold the loop until its work sets `started`, so that a
    timeout cannot pass before that however long the thread takes."""
    await asyncio.sleep(0)
    assert started.wait(60)


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "warehouse.duckdb")


@pytest_asyncio.fixture
async def database(path):
    database = DuckDBDatabaseUtility(path)
    await database.connect()
    await database.transaction(Lane.CONTROL, lambda session: session.execute("CREATE TABLE t (a INTEGER)"))
    try:
        yield database
    finally:
        await database.disconnect()


@pytest.fixture
def recorder(monkeypatch):
    recorder = Recorder()
    attach = DuckDBSession._attach
    monkeypatch.setattr(
        DuckDBSession,
        "_attach",
        lambda session, cursor: attach(session, RecordingCursor(cursor, recorder)),
    )
    return recorder


@pytest.fixture
def interrupted(monkeypatch):
    """Set when a caller asks for its work to be interrupted."""
    event = threading.Event()
    interrupt = DuckDBSession._interrupt

    def spy(session):
        interrupt(session)
        event.set()

    monkeypatch.setattr(DuckDBSession, "_interrupt", spy)
    return event


@pytest.mark.asyncio
async def test_a_transaction_commits_or_rolls_back_as_one_unit(database):
    def work(session):
        insert(session)
        insert(session)
        return "both"

    assert await database.transaction(Lane.WORK, work) == "both"
    assert await count(database) == 2
    error = ValueError("half way")

    def failing(session):
        insert(session)
        raise error

    with pytest.raises(ValueError) as raised:
        await database.transaction(Lane.WORK, failing)
    assert raised.value is error
    assert await count(database) == 2


@pytest.mark.asyncio
@pytest.mark.parametrize("where", ["BEGIN", "work", "_commit"])
@pytest.mark.parametrize(
    "error", [duckdb.InterruptException("Query interrupted"), Stop()], ids=["engine", "base"]
)
async def test_interrupted_begin_or_commit_is_followed_by_rollback(
    database, recorder, monkeypatch, where, error
):
    def work(session):
        insert(session)
        if where == "work":
            raise error

    if where == "BEGIN":
        recorder.faults["BEGIN"] = error  # ROLLBACK then finds no transaction, which is ignored.
    if where == "_commit":

        def fail(session):
            raise error

        monkeypatch.setattr(database, "_commit", fail)

    with pytest.raises(type(error)) as raised:
        await database.transaction(Lane.WORK, work)

    assert raised.value is error
    assert recorder.sent[-1] == "ROLLBACK"
    assert "COMMIT" not in recorder.sent
    assert await count(database) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failing, failure",
    [
        ("INSERT INTO pointer VALUES (2, 0)", duckdb.ConstraintException),
        ("UPDATE pointer SET token = token + 1 WHERE slot = 1", duckdb.TransactionException),
    ],
    ids=["constraint", "conflict"],
)
async def test_work_that_catches_an_error_that_aborted_it_is_not_reported_committed(
    database, failing, failure
):
    await database.transaction(
        Lane.CONTROL,
        lambda session: session.execute(
            "CREATE TABLE pointer (slot INTEGER PRIMARY KEY CHECK (slot = 1), token BIGINT); "
            "INSERT INTO pointer VALUES (1, 0)"
        ),
    )
    holding, release = threading.Event(), threading.Event()
    caught, after = [], []

    def hold(session):  # An overlapping write of the pointer, for the conflict.
        session.execute("UPDATE pointer SET token = token + 1 WHERE slot = 1")
        holding.set()
        release.wait(60)

    def work(session):
        insert(session)
        try:
            session.execute(failing)
        except failure as error:
            caught.append(error)
        return "done"

    holder = asyncio.create_task(database.transaction(Lane.WORK, hold))
    await on_thread(holding)
    try:
        with pytest.raises(duckdb.TransactionException, match="aborted"):
            await database.transaction(Lane.WORK, work, after_commit=lambda: after.append(True))
    finally:
        release.set()
        await holder

    assert len(caught) == 1
    assert after == []
    assert await count(database) == 0


@pytest.mark.asyncio
async def test_work_that_catches_a_refused_statement_still_commits(database):
    def work(session):
        insert(session)
        with pytest.raises(duckdb.CatalogException):
            session.execute("SELECT * FROM missing")  # Refused before it ran, so nothing was aborted.

    await database.transaction(Lane.WORK, work)

    assert await count(database) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failure",
    [duckdb.TransactionException("cannot rollback"), duckdb.ConnectionException("closed")],
    ids=["transaction", "connection"],
)
async def test_failed_rollback_ends_the_process_only_on_an_engine_failure(database, recorder, failure):
    recorder.faults["ROLLBACK"] = failure

    def failing(session):
        raise ValueError("the work failed")

    with pytest.raises(ValueError, match="the work failed"):
        await database.transaction(Lane.WORK, failing)
    assert await database.read(lambda session: "read") == "read"


def test_failed_rollback_ends_the_process(path, tmp_path):
    result = child(OWNER.format(body=ROLLBACK_FAILS), path, directory=tmp_path)

    assert result.returncode == 70, result.stderr
    assert "CRITICAL warehouse" in result.stderr
    assert "survived" not in result.stdout


def test_a_commit_that_raises_ends_the_process_without_closing_the_database(path, tmp_path):
    result = child(OWNER.format(body=COMMIT_FAILS), path, directory=tmp_path)

    assert result.returncode == 70, result.stderr
    assert "CRITICAL warehouse A COMMIT raised" in result.stderr
    assert "Failed to commit" in result.stderr
    assert "survived" not in result.stdout
    assert Path(f"{path}.wal").exists()  # A close would have folded the log into the file.
    with duckdb.connect(path) as recovered:
        assert recovered.execute("SELECT k FROM keyed").fetchall() == [(1,)]


def test_whatever_a_commit_raises_ends_the_process(path, tmp_path):
    result = child(OWNER.format(body=COMMIT_IS_STOPPED), path, directory=tmp_path)

    assert result.returncode == 70, result.stderr
    assert "CRITICAL warehouse A COMMIT raised" in result.stderr
    assert "survived" not in result.stdout


def test_a_statement_that_fails_to_commit_by_itself_ends_the_process(path, tmp_path):
    result = child(OWNER.format(body=AUTOCOMMIT_FAILS), path, directory=tmp_path)

    assert result.returncode == 70, result.stderr
    assert "CRITICAL warehouse A COMMIT raised" in result.stderr
    assert "Failed to commit" in result.stderr
    assert "survived" not in result.stdout


# The second database has a name that a statement has to quote.
@pytest.mark.parametrize(
    "name, statement",
    [
        ("warehouse", "COPY FROM DATABASE warehouse TO backup_target"),
        ("my-warehouse", 'COPY FROM DATABASE "my-warehouse" TO backup_target'),
    ],
)
def test_a_copy_that_fails_to_commit_fails_the_backup_alone(tmp_path, name, statement):
    path = str(tmp_path / f"{name}.duckdb")

    result = child(OWNER.format(body=BACKUP_FAILS), path, statement, directory=tmp_path)

    assert result.returncode == 0, result.stderr
    assert "Failed to commit" in result.stdout
    assert "survived" in result.stdout
    with duckdb.connect(path) as database:
        assert database.execute("SELECT count(*) FROM t").fetchall() == [(60001,)]


@pytest.mark.parametrize(
    "name, statement",
    [
        ("warehouse", "COPY FROM DATABASE other TO WAREHOUSE"),
        ("my-warehouse", 'COPY FROM DATABASE other TO "my-warehouse"'),
    ],
)
def test_a_copy_into_the_database_that_fails_to_commit_ends_the_process(tmp_path, name, statement):
    path = str(tmp_path / f"{name}.duckdb")

    result = child(OWNER.format(body=COPY_IN_FAILS), path, statement, directory=tmp_path)

    assert result.returncode == 70, result.stderr
    assert "CRITICAL warehouse A COMMIT raised" in result.stderr
    assert "Failed to commit" in result.stderr
    assert "survived" not in result.stdout


def test_an_engine_failure_of_a_statement_ends_the_process(path, tmp_path):
    result = child(OWNER.format(body=ENGINE_FAILS), path, directory=tmp_path)

    assert result.returncode == 70, result.stderr
    assert "CRITICAL warehouse A statement raised an engine error" in result.stderr
    assert "InternalException" in result.stderr
    assert "survived" not in result.stdout


def test_an_engine_failure_outside_a_statement_ends_the_process(path, tmp_path):
    result = child(OWNER.format(body=ENGINE_FAILS_ELSEWHERE), path, directory=tmp_path)

    assert result.returncode == 70, result.stderr
    assert "CRITICAL warehouse The engine failed" in result.stderr
    assert "survived" not in result.stdout


def test_the_exit_status_is_the_one_of_a_failed_engine():
    assert ENGINE_FAILED_STATUS == ExitStatus.ENGINE_FAILED


@pytest.mark.asyncio
async def test_after_commit_runs_on_the_pool_thread_once_the_commit_is_visible(database, monkeypatch):
    seen = {}

    def work(session):
        seen["work"] = threading.current_thread().name
        insert(session)
        return "done"

    def after():
        seen["after"] = threading.current_thread().name
        cursor = database._root.cursor()
        seen["rows"] = cursor.execute("SELECT count(*) FROM t").fetchall()
        cursor.close()

    assert await database.transaction(Lane.CONTROL, work, after_commit=after) == "done"
    assert seen["after"] == seen["work"]
    assert seen["work"].startswith("wh-control")
    assert seen["rows"] == [(1,)]

    def failing(session):
        raise ValueError("no")

    called = []
    with pytest.raises(ValueError):
        await database.transaction(Lane.CONTROL, failing, after_commit=lambda: called.append(True))

    def refuse(session):
        raise ValueError("no commit")

    monkeypatch.setattr(database, "_commit", refuse)
    with pytest.raises(ValueError):
        await database.transaction(Lane.CONTROL, insert, after_commit=lambda: called.append(True))
    assert called == []


@pytest.mark.asyncio
async def test_after_commit_that_raises_leaves_the_commit_and_reaches_the_caller(database):
    error = ValueError("the index was not updated")

    def fail():
        raise error

    with pytest.raises(ValueError) as raised:
        await database.transaction(Lane.CONTROL, insert, after_commit=fail)

    assert raised.value is error
    assert await count(database) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("method", METHODS)
async def test_a_cancelled_caller_waits_for_its_thread_and_the_transaction_rolls_back(database, method):
    started, finished = threading.Event(), threading.Event()
    outcome = []

    def work(session):
        try:
            if method != "autocommit":  # There each statement commits by itself.
                insert(session)
            started.set()
            session.execute(f"INSERT INTO t {LONG_QUERY}")
        except BaseException as error:
            outcome.append(type(error))
            raise
        finally:
            finished.set()

    task = asyncio.create_task(submit(database, method, work))
    await on_thread(started)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert finished.is_set()
    assert outcome == [duckdb.InterruptException]
    assert await count(database) == 0


@pytest.mark.asyncio
@pytest.mark.parametrize("method", METHODS)
async def test_a_timed_out_caller_waits_for_its_thread_and_the_transaction_rolls_back(database, method):
    started, finished = threading.Event(), threading.Event()
    outcome = []

    def work(session):
        try:
            if method != "autocommit":  # There each statement commits by itself.
                insert(session)
            started.set()
            session.execute(f"INSERT INTO t {LONG_QUERY}")
        except BaseException as error:
            outcome.append(type(error))
            raise
        finally:
            finished.set()

    task = asyncio.create_task(submit(database, method, work, timeout=3))
    await started_before_the_time_counts(started)
    with pytest.raises(TimeoutError):
        await task

    assert finished.is_set()
    assert outcome == [duckdb.InterruptException]
    assert await count(database) == 0


@pytest.mark.asyncio
async def test_work_that_ignores_a_cancellation_is_not_committed(database, interrupted):
    started, resume = threading.Event(), threading.Event()

    def work(session):
        insert(session)
        started.set()
        resume.wait(60)  # No statement runs, so there is nothing to interrupt.

    task = asyncio.create_task(database.transaction(Lane.WORK, work))
    await on_thread(started)
    task.cancel()
    await on_thread(interrupted)
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert await count(database) == 0


@pytest.mark.asyncio
async def test_the_next_statement_after_a_cancellation_is_refused(database, interrupted):
    started, resume = threading.Event(), threading.Event()
    outcome = []

    def work(session):
        started.set()
        resume.wait(60)
        try:
            insert(session)
        except duckdb.InterruptException:
            outcome.append("refused")
            raise

    task = asyncio.create_task(database.transaction(Lane.WORK, work))
    await on_thread(started)
    task.cancel()
    await on_thread(interrupted)
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert outcome == ["refused"]


@pytest.mark.asyncio
async def test_an_interrupt_that_came_before_the_statement_started_is_sent_again(
    database, recorder, interrupted
):
    paused, resume = threading.Event(), threading.Event()

    def pause():
        paused.set()
        resume.wait(60)

    recorder.pauses[LONG_QUERY] = pause
    outcome = []

    def work(session):
        try:
            session.rows(LONG_QUERY)
        except BaseException as error:
            outcome.append(type(error))
            raise

    task = asyncio.create_task(database.transaction(Lane.WORK, work))
    await on_thread(paused)
    task.cancel()
    await on_thread(interrupted)  # The engine was idle, so this one is lost.
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert outcome == [duckdb.InterruptException]


@pytest.mark.asyncio
async def test_a_caller_cancelled_again_still_waits_for_its_thread(database, interrupted):
    started, resume, finished = threading.Event(), threading.Event(), threading.Event()

    def work(session):
        started.set()
        resume.wait(60)
        finished.set()

    task = asyncio.create_task(database.transaction(Lane.WORK, work))
    await on_thread(started)
    task.cancel()
    await on_thread(interrupted)
    task.cancel()
    done, _ = await asyncio.wait({task}, timeout=0.2)
    assert not done
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert finished.is_set()


@pytest.mark.asyncio
async def test_a_caller_cancelled_while_it_waits_out_a_timeout_is_cancelled(database, interrupted):
    running, resume = threading.Event(), threading.Event()

    def work(session):
        running.set()
        resume.wait(60)  # No statement runs, so the interrupt of the timeout does not end it.

    task = asyncio.create_task(database.transaction(Lane.WORK, work, timeout=0.1))
    await started_before_the_time_counts(running)
    await on_thread(interrupted)  # The time is up, and the caller waits for the thread.
    task.cancel()
    await asyncio.sleep(0)  # The cancellation reaches the waiting caller.
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task


@pytest.mark.asyncio
async def test_a_caller_cancelled_during_rollback_does_not_interrupt_it(database, recorder, interrupted):
    rolling, resume = threading.Event(), threading.Event()

    def pause():
        rolling.set()
        resume.wait(60)

    def failing(session):
        insert(session)
        raise ValueError("the work failed")

    recorder.pauses["ROLLBACK"] = pause
    task = asyncio.create_task(database.transaction(Lane.WORK, failing))
    await on_thread(rolling)
    task.cancel()
    await on_thread(interrupted)
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert recorder.interrupts == 0
    assert await count(database) == 0


@pytest.mark.asyncio
async def test_a_caller_cancelled_during_commit_does_not_interrupt_it(database, recorder, interrupted):
    committing, resume = threading.Event(), threading.Event()

    def pause():
        committing.set()
        resume.wait(60)

    recorder.pauses["COMMIT"] = pause
    after = []
    task = asyncio.create_task(
        database.transaction(Lane.WORK, insert, after_commit=lambda: after.append(True))
    )
    await on_thread(committing)
    task.cancel()
    await on_thread(interrupted)
    resume.set()
    with pytest.raises(asyncio.CancelledError):
        await task

    assert recorder.interrupts == 0
    assert after == [True]  # The commit stands, so what has to follow it still runs.
    assert await count(database) == 1


@pytest.mark.asyncio
async def test_work_cancelled_while_it_waits_for_a_thread_never_runs(database):
    started, resume = threading.Event(), threading.Event()
    ran = []

    def hold(session):
        started.set()
        resume.wait(60)

    holder = asyncio.create_task(database.transaction(Lane.CONTROL, hold))
    await on_thread(started)
    queued = asyncio.create_task(database.transaction(Lane.CONTROL, lambda session: ran.append(True)))
    await asyncio.sleep(0)
    queued.cancel()
    done, _ = await asyncio.wait({queued}, timeout=10)  # The holder keeps the only thread.
    resume.set()
    await holder
    assert done and queued.cancelled()
    await database.transaction(Lane.CONTROL, lambda session: None)
    assert ran == []


@pytest.mark.asyncio
async def test_a_timeout_does_not_count_the_wait_for_a_thread(database):
    started = threading.Event()

    def hold(session):
        started.set()
        threading.Event().wait(4)

    holder = asyncio.create_task(database.transaction(Lane.CONTROL, hold))
    await on_thread(started)

    assert await database.transaction(Lane.CONTROL, lambda session: "ran", timeout=3) == "ran"
    await holder


@pytest.mark.asyncio
async def test_each_lane_runs_as_many_units_at_once_as_it_has_threads(database):
    assert dict(LANE_THREADS) == {Lane.READ: 3, Lane.WORK: 2, Lane.CONTROL: 1, Lane.MAINTENANCE: 1}
    for lane, threads in LANE_THREADS.items():
        together = threading.Barrier(threads, timeout=60)
        names = set()

        def work(session, together=together, names=names):
            names.add(threading.current_thread().name)
            together.wait()

        await asyncio.gather(*(database.read(work, lane=lane) for _ in range(2 * threads)))

        assert len(names) == threads
        assert all(name.startswith(f"{lane.value}_") for name in names)


@pytest.mark.asyncio
async def test_the_read_lane_refuses_the_36th_read_while_the_probe_still_answers(database):
    release = threading.Event()

    def hold(session):
        release.wait(60)

    admitted = LANE_THREADS[Lane.READ] + READ_BACKLOG
    assert admitted == 35
    reads = [asyncio.create_task(database.read(hold)) for _ in range(admitted)]
    await asyncio.sleep(0)  # Every read is submitted.
    try:
        with pytest.raises(DatabaseBusyError):
            await asyncio.wait_for(database.read(hold), 10)  # An admitted read would wait its turn.
        await asyncio.wait_for(database.ping(), 30)
        await database.transaction(Lane.CONTROL, insert)  # The other lanes are not affected.
        # A read cancelled while it waits gives its place back at once.
        for task in reads[-5:]:
            task.cancel()
        done, _ = await asyncio.wait(reads[-5:], timeout=10)  # The threads are all still held.
        assert len(done) == 5
        reads[-5:] = [asyncio.create_task(database.read(hold)) for _ in range(5)]
        await asyncio.sleep(0)
        with pytest.raises(DatabaseBusyError):
            await asyncio.wait_for(database.read(hold), 10)
    finally:
        release.set()
        results = await asyncio.gather(*reads, return_exceptions=True)
    assert results == [None] * admitted
    assert await database.read(lambda session: "free") == "free"


@pytest.mark.asyncio
async def test_a_cancelled_ping_does_not_wait_for_its_thread(database, recorder):
    paused, resume, left = threading.Event(), threading.Event(), threading.Event()

    def pause():
        paused.set()
        resume.wait(60)
        left.set()

    recorder.pauses["SELECT 1"] = pause
    pinging = asyncio.create_task(database.ping())
    await on_thread(paused)
    pinging.cancel()  # What a readiness budget does when it runs out.
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(pinging, 30)
    assert not left.is_set()  # The thread still sits in the statement.
    resume.set()
    recorder.pauses.clear()
    await database.ping()


@pytest.mark.asyncio
async def test_ping_reports_a_database_that_cannot_answer(database, recorder):
    recorder.faults["SELECT 1"] = duckdb.IOException("injected")

    with pytest.raises(duckdb.IOException, match="injected"):
        await database.ping()

    await database.ping()


@pytest.mark.asyncio
async def test_a_read_and_an_autocommit_unit_end_with_rollback(database, recorder):
    await database.read(lambda session: session.rows("SELECT a FROM t"))
    assert recorder.sent == ["BEGIN", "SELECT a FROM t", "ROLLBACK"]

    recorder.sent.clear()
    await database.autocommit(Lane.MAINTENANCE, lambda session: session.rows("SELECT a FROM t"))
    assert recorder.sent == ["SELECT a FROM t", "ROLLBACK"]

    def failing(session):
        session.rows("SELECT a FROM t")
        raise ValueError("the work failed")

    recorder.sent.clear()
    with pytest.raises(ValueError):
        await database.read(failing)
    assert recorder.sent == ["BEGIN", "SELECT a FROM t", "ROLLBACK"]

    recorder.sent.clear()
    with pytest.raises(ValueError):
        await database.autocommit(Lane.MAINTENANCE, failing)
    assert recorder.sent == ["SELECT a FROM t", "ROLLBACK"]


@pytest.mark.asyncio
async def test_a_unit_given_up_leaves_its_cleanup_to_a_call_of_its_own(database, tmp_path):
    attached = "SELECT database_name FROM duckdb_databases() WHERE database_name = 'backup_target'"
    started = threading.Event()

    def backup(session):
        session.execute(f"ATTACH '{tmp_path / 'copy.duckdb'}' AS backup_target")
        try:
            started.set()
            session.execute(f"INSERT INTO t {LONG_QUERY}")
        finally:
            session.execute("DETACH backup_target")  # Refused: the caller no longer waits.

    task = asyncio.create_task(database.autocommit(Lane.MAINTENANCE, backup))
    await on_thread(started)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task
    assert await database.read(lambda session: session.rows(attached)) == [("backup_target",)]

    await database.autocommit(
        Lane.MAINTENANCE, lambda session: session.execute("DETACH DATABASE IF EXISTS backup_target")
    )
    assert await database.read(lambda session: session.rows(attached)) == []


@pytest.mark.asyncio
async def test_a_read_is_rolled_back_and_autocommit_commits_each_statement(database):
    assert await database.read(lambda session: session.affected("INSERT INTO t VALUES (1)")) == 1
    assert await count(database) == 0

    def checkpoint(session):
        insert(session)
        session.execute("CHECKPOINT")

    await database.autocommit(Lane.MAINTENANCE, checkpoint)
    assert await count(database) == 1
    with pytest.raises(duckdb.TransactionException, match="CHECKPOINT"):
        await database.transaction(Lane.CONTROL, checkpoint)

    def failing(session):
        insert(session)
        raise ValueError("after the insert")

    with pytest.raises(ValueError):
        await database.autocommit(Lane.MAINTENANCE, failing)
    assert await count(database) == 2


@pytest.mark.asyncio
async def test_the_session_fetches_rows_one_row_and_row_counts(database):
    def work(session):
        assert session.affected("INSERT INTO t VALUES (?), (?)", [1, 2]) == 2
        session.execute("UPDATE t SET a = a + 1; DELETE FROM t WHERE a > 2")
        assert session.rows("SELECT a FROM t") == [(2,)]
        assert session.one("SELECT a FROM t WHERE a = ?", [2]) == (2,)
        assert session.one("SELECT a FROM t WHERE a = $a", {"a": 99}) is None
        with pytest.raises(RuntimeError, match="at most one row"):
            session.one("SELECT * FROM range(2)")
        with pytest.raises(RuntimeError, match="no row count"):
            session.affected("CREATE TABLE other (a INTEGER)")

    await database.transaction(Lane.WORK, work)


@pytest.mark.asyncio
async def test_every_statement_is_fetched_to_the_end(database):
    with pytest.raises(duckdb.InvalidInputException):
        await database.transaction(Lane.WORK, lambda session: session.execute(LATE_FAILURE))


@pytest.mark.asyncio
async def test_pool_threads_alone_call_the_engine_and_close_their_cursors(path, monkeypatch):
    calls = []
    connect = duckdb.connect

    def connect_spied(*args, **kwargs):
        calls.append(("root", "connect", threading.current_thread()))
        return Spy(connect(*args, **kwargs), "root", calls)

    monkeypatch.setattr(duckdb, "connect", connect_spied)
    database = DuckDBDatabaseUtility(path)
    await database.connect()
    try:
        await database.transaction(Lane.CONTROL, lambda s: s.execute("CREATE TABLE t (a INTEGER)"))
        await database.transaction(Lane.WORK, insert)
        await database.read(lambda session: session.rows("SELECT a FROM t"))
        await database.autocommit(Lane.MAINTENANCE, lambda session: session.execute("CHECKPOINT"))
        await database.ping()

        def failing(session):
            raise ValueError("the work failed")

        for method in METHODS:  # The cursor of a unit that fails is closed as well.
            with pytest.raises(ValueError):
                await submit(database, method, failing)
    finally:
        await database.disconnect()

    loop = threading.current_thread()
    assert [action for _, action, thread in calls if thread is loop] == []
    cursors = {}
    for name, action, thread in calls:
        if name != "root":
            cursors.setdefault(name, []).append((action, thread.name))
    for used in cursors.values():
        assert [action for action, _ in used if action == "close"] == ["close"]
        assert used[-1][0] == "close"
        assert len({thread for _, thread in used}) == 1  # Closed where it was used.
    assert sorted(used[0][1].rsplit("_", 1)[0] for used in cursors.values()) == [
        "wh-control",
        "wh-maint",
        "wh-maint",
        "wh-read",
        "wh-read",
        "wh-read-probe",
        "wh-work",
        "wh-work",
    ]


@pytest.mark.asyncio
async def test_the_engine_runs_with_the_given_settings(path):
    database = DuckDBDatabaseUtility(path, threads=3, memory_limit="200MB")
    await database.connect()
    try:
        settings = await database.read(
            lambda session: session.rows(
                "SELECT name, value FROM duckdb_settings() WHERE name IN "
                "('threads', 'memory_limit', 'autoinstall_known_extensions', 'python_enable_replacements')"
            )
        )
    finally:
        await database.disconnect()
    assert dict(settings) == {
        "threads": "3",
        "memory_limit": "190.7 MiB",
        "autoinstall_known_extensions": "false",
        "python_enable_replacements": "false",
    }


@pytest.mark.asyncio
async def test_lock_down_keeps_the_engine_inside_its_directories(database, tmp_path_factory):
    backups = tmp_path_factory.mktemp("backups")
    outside = tmp_path_factory.mktemp("outside")
    (outside / "data.csv").write_text("a\n1\n")
    linked = outside.parent / f"linked-{outside.name}"
    linked.symlink_to(backups)

    await database.lock_down([linked])

    def attach(target):
        def work(session):
            session.execute(f"ATTACH '{target}' AS copy")
            session.execute("DETACH copy")

        return work

    await database.autocommit(Lane.MAINTENANCE, attach(linked / "by-link.duckdb"))
    await database.autocommit(Lane.MAINTENANCE, attach(backups.resolve() / "by-target.duckdb"))
    for statement, error in (
        (f"SELECT * FROM read_csv('{outside / 'data.csv'}')", duckdb.PermissionException),
        (f"ATTACH '{outside / 'copy.duckdb'}' AS copy", duckdb.PermissionException),
        ("SET threads = 1", duckdb.InvalidInputException),
    ):
        with pytest.raises(error):
            await database.autocommit(Lane.CONTROL, lambda session, sql=statement: session.execute(sql))
    await database.transaction(Lane.CONTROL, insert)
    await database.autocommit(Lane.MAINTENANCE, lambda session: session.execute("CHECKPOINT"))


@pytest.mark.asyncio
async def test_a_motherduck_database_is_not_locked_down(database, monkeypatch):
    monkeypatch.setattr(DuckDBDatabaseUtility, "is_motherduck", property(lambda self: True))

    with pytest.raises(RuntimeError, match="cannot be locked down"):
        await database.lock_down([])
    # Its settings are still free, as the engine needs external access to reach the service.
    await database.autocommit(Lane.CONTROL, lambda session: session.execute("SET threads = 1"))


@pytest.mark.asyncio
async def test_sizes_are_measured_without_opening_the_database_file(database, path, tmp_path):
    await database.transaction(
        Lane.CONTROL, lambda session: session.execute("INSERT INTO t SELECT range FROM range(1000)")
    )

    sizes = await database.sizes()

    assert sizes.database_bytes == os.stat(path).st_size
    assert sizes.wal_bytes == os.stat(f"{path}.wal").st_size > 0
    assert abs(sizes.disk_free_bytes - shutil.disk_usage(tmp_path).free) < 2**30  # Others write too.

    await database.autocommit(Lane.MAINTENANCE, lambda session: session.execute("CHECKPOINT"))
    assert not os.path.exists(f"{path}.wal")  # As after a clean start.
    sizes = await database.sizes()
    assert (sizes.database_bytes, sizes.wal_bytes) == (os.stat(path).st_size, 0)
    # Closing any descriptor on the file would have dropped the engine's lock.
    assert child(ENGINE_OPEN, path, directory=tmp_path).stdout == "refused\n"


@pytest.mark.asyncio
async def test_sizes_of_a_motherduck_database_come_from_the_engine(database, monkeypatch):
    await database.transaction(  # Several blocks of rows.
        Lane.CONTROL,
        lambda session: session.execute(
            "CREATE TABLE u AS SELECT range AS a, md5(range::VARCHAR) AS b FROM range(50000)"
        ),
    )
    await database.autocommit(Lane.CONTROL, lambda session: session.execute("CHECKPOINT"))
    block_size, total_blocks = await database.read(
        lambda session: session.one(
            "SELECT block_size, total_blocks FROM pragma_database_size() "
            "WHERE database_name = current_database()"
        )
    )
    monkeypatch.setattr(DuckDBDatabaseUtility, "is_motherduck", property(lambda self: True))

    sizes = await database.sizes()

    assert total_blocks > 1
    assert sizes.database_bytes == block_size * total_blocks
    assert (sizes.wal_bytes, sizes.disk_free_bytes) == (None, None)


@pytest.mark.asyncio
async def test_a_second_process_exits_because_of_the_sidecar_lock(database, path, tmp_path):
    # The owner's own open and close of the file drops DuckDB's lock.
    await asyncio.to_thread(Path(path).read_bytes)
    assert child(ENGINE_OPEN, path, directory=tmp_path).stdout == "opened\n"

    for arguments in ((path,), (path, "read-only")):
        result = child(CONNECT, *arguments, directory=tmp_path)

        assert result.returncode == 75, result.stderr
        assert "holds the lock of" in result.stdout


@pytest.mark.asyncio
async def test_a_file_held_by_another_engine_is_refused_and_no_lock_is_kept(path, tmp_path):
    holder = await asyncio.create_subprocess_exec(
        sys.executable,
        "-c",
        HOLD,
        path,
        env=environment(tmp_path),
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
    )
    database = DuckDBDatabaseUtility(path)
    try:
        assert await asyncio.wait_for(holder.stdout.readline(), 120) == b"held\n"
        with pytest.raises(DatabaseOwnedError) as refused:
            await database.connect()
        assert isinstance(refused.value.__cause__, duckdb.IOException)
    finally:
        try:
            await asyncio.wait_for(holder.communicate(b"\n"), 120)
        finally:
            if holder.returncode is None:
                holder.kill()
                await holder.wait()
    await database.connect()  # The sidecar lock of the refused attempt was released.
    await database.disconnect()


@pytest.mark.asyncio
async def test_closing_releases_both_locks(path, tmp_path):
    database = DuckDBDatabaseUtility(path)
    await database.connect()
    assert child(BOTH_LOCKS, path, directory=tmp_path).returncode != 0

    await database.disconnect()

    result = child(BOTH_LOCKS, path, directory=tmp_path)
    assert result.stdout == "free\n", result.stderr


@pytest.mark.asyncio
async def test_disconnect_waits_for_the_work_in_progress_and_refuses_new_work(path):
    database = DuckDBDatabaseUtility(path)
    await database.connect()
    await database.transaction(Lane.CONTROL, lambda session: session.execute("CREATE TABLE t (a INTEGER)"))
    started, resume = threading.Event(), threading.Event()

    def work(session):
        insert(session)
        started.set()
        resume.wait(60)

    running = asyncio.create_task(database.transaction(Lane.WORK, work))
    await on_thread(started)
    closing = asyncio.create_task(database.disconnect())
    done, _ = await asyncio.wait({closing}, timeout=0.5)
    assert not done
    for refused in (database.read(lambda session: None), database.ping()):
        with pytest.raises(RuntimeError, match="not connected"):
            await refused
    resume.set()
    await running
    await closing
    with duckdb.connect(path) as reopened:
        assert reopened.execute("SELECT a FROM t").fetchall() == [(1,)]


@pytest.mark.asyncio
async def test_disconnect_runs_the_work_that_still_waits_for_a_thread(path, monkeypatch):
    database = DuckDBDatabaseUtility(path)
    await database.connect()
    await database.transaction(Lane.CONTROL, lambda session: session.execute("CREATE TABLE t (a INTEGER)"))
    started, resume, draining = threading.Event(), threading.Event(), threading.Event()
    control = database._executors[Lane.CONTROL]
    shutdown = control.shutdown

    def drain(wait=True, **options):
        shutdown(wait=False, **options)  # Whatever it drops of its queue is gone when this returns.
        draining.set()
        shutdown(wait=wait, **options)

    monkeypatch.setattr(control, "shutdown", drain)

    def hold(session):
        started.set()
        resume.wait(60)

    def write(session):
        insert(session)
        return "written"

    holder = asyncio.create_task(database.transaction(Lane.CONTROL, hold))
    await on_thread(started)
    queued = asyncio.create_task(database.transaction(Lane.CONTROL, write))  # The lane has one thread.
    await asyncio.sleep(0)
    closing = asyncio.create_task(database.disconnect())
    await on_thread(draining)
    resume.set()

    await holder
    assert await queued == "written"
    await closing
    with duckdb.connect(path) as reopened:
        assert reopened.execute("SELECT a FROM t").fetchall() == [(1,)]


@pytest.mark.asyncio
async def test_a_database_connects_once_and_works_only_while_connected(path):
    database = DuckDBDatabaseUtility(path)
    with pytest.raises(RuntimeError, match="not connected"):
        await database.transaction(Lane.CONTROL, lambda session: None)
    await database.connect()
    try:
        with pytest.raises(RuntimeError, match="already connected"):
            await database.connect()
    finally:
        await database.disconnect()
    await database.connect()
    await database.ping()
    await database.disconnect()


@pytest.mark.asyncio
async def test_a_read_only_database_reads_and_creates_no_lock_file(path):
    owner = DuckDBDatabaseUtility(path)
    await owner.connect()
    await owner.transaction(Lane.CONTROL, lambda session: session.execute("CREATE TABLE t (a INTEGER)"))
    await owner.disconnect()
    os.remove(f"{path}.lock")
    reader = DuckDBDatabaseUtility(path, read_only=True)
    await reader.connect()
    try:
        assert await count(reader) == 0
        with pytest.raises(duckdb.InvalidInputException, match="read-only"):
            await reader.transaction(Lane.CONTROL, insert)
    finally:
        await reader.disconnect()
    assert not os.path.exists(f"{path}.lock")


@pytest.mark.asyncio
async def test_a_read_only_open_leaves_a_database_and_its_log_as_they_are(path, tmp_path):
    assert child(LEAVES_A_LOG, path, directory=tmp_path).returncode == 0
    files = Path(path), Path(f"{path}.wal")
    before = [file.read_bytes() for file in files]

    reader = DuckDBDatabaseUtility(path, read_only=True)
    await reader.connect()
    try:
        assert await count(reader) == 1  # The log is replayed, in memory only.
    finally:
        await reader.disconnect()

    assert [file.read_bytes() for file in files] == before


@pytest.mark.asyncio
async def test_read_only_openers_share_the_lock(path):
    owner = DuckDBDatabaseUtility(path)
    await owner.connect()
    await owner.transaction(Lane.CONTROL, lambda session: session.execute("CREATE TABLE t (a INTEGER)"))
    await owner.disconnect()
    first = DuckDBDatabaseUtility(path, read_only=True)
    second = DuckDBDatabaseUtility(path, read_only=True)
    await first.connect()
    try:
        await second.connect()
        assert await count(second) == 0
    finally:
        await second.disconnect()
        await first.disconnect()


@pytest.mark.asyncio
async def test_connecting_creates_the_directory_of_a_new_database(tmp_path):
    path = tmp_path / "not" / "yet" / "warehouse.duckdb"
    database = DuckDBDatabaseUtility(path)

    await database.connect()
    await database.disconnect()

    assert path.is_file()


@pytest.mark.asyncio
async def test_a_database_reached_through_a_link_is_locked_beside_its_file(tmp_path):
    target = tmp_path / "volume" / "warehouse.duckdb"
    database = DuckDBDatabaseUtility(target)
    await database.connect()
    await database.disconnect()
    link = tmp_path / "warehouse.duckdb"
    link.symlink_to(target)
    database = DuckDBDatabaseUtility(link)
    await database.connect()
    try:
        await asyncio.to_thread(target.read_bytes)  # Drops the engine's lock, not the sidecar lock.
        engine = child(ENGINE_OPEN, str(target), directory=tmp_path)
        second = child(CONNECT, str(target), directory=tmp_path)
    finally:
        await database.disconnect()

    assert engine.stdout == "opened\n", engine.stderr
    assert second.returncode == 75, second.stderr
    assert "holds the lock of" in second.stdout


def test_the_database_must_be_a_path_or_a_name():
    with pytest.raises(TypeError):
        DuckDBDatabaseUtility(None)


def test_the_utility_knows_nothing_of_the_warehouse():
    source = Path(find_spec("utilities.database.duckdb").origin).read_text()
    imported = [
        name
        for node in ast.walk(ast.parse(source))
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for name in ([node.module] if isinstance(node, ast.ImportFrom) else [a.name for a in node.names])
    ]
    assert not [name for name in imported if "warehouse" in name]

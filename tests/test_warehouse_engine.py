"""The DuckDB behaviours the warehouse relies on, pinned on the engine itself.

A test that takes `engine` runs against a file under tmp_path and, when WAREHOUSE_TEST_MOTHERDUCK names a
database, against MotherDuck too. Facts about files, processes and file locks run against a file only. A
failure here means the engine changed, and the code that rests on the behaviour has to be looked at."""

import fcntl
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

import duckdb
import pytest

MOTHERDUCK = os.environ.get("WAREHOUSE_TEST_MOTHERDUCK", "")
# Long enough to be interrupted, and bounded in case an interrupt is lost.
LONG_QUERY = "SELECT count(*) FROM range(50000) a, range(50000) b WHERE (a.range + b.range) % 7 = 3"

SECOND_OPEN = """
import sys, duckdb
for read_only in (False, True):
    try:
        duckdb.connect(sys.argv[1], read_only=read_only).close()
        print("opened")
    except duckdb.IOException as error:
        print("refused", "Could not set lock on file" in str(error))
"""

LOCKS_AFTER_FILE_HANDLING = """
import fcntl, os, sys, duckdb
duckdb.connect(sys.argv[1], read_only=True).close()
print("the engine lock is gone")
try:
    fcntl.flock(os.open(sys.argv[1] + ".lock", os.O_RDWR), fcntl.LOCK_EX | fcntl.LOCK_NB)
except BlockingIOError:
    print("the sidecar lock holds")
"""

TWO_CHECKS_ON_ONE_COLUMN = """
import sys, duckdb
database = duckdb.connect(sys.argv[1])
database.execute(
    "CREATE TABLE run (urn VARCHAR, status VARCHAR, finished_at INTEGER, error_code VARCHAR, "
    "CHECK ((status = 'RUNNING') = (finished_at IS NULL)), "
    "CHECK ((status = 'FAILED') = (error_code IS NOT NULL)))"
)
database.execute("INSERT INTO run VALUES ('u1', 'FAILED', 1, 'STALE_BASE')")
for statement in ("UPDATE run SET error_code = NULL WHERE urn = 'u1'", "SELECT 1"):
    try:
        database.cursor().execute(statement).fetchall()
        print("ran")
    except duckdb.Error as error:
        print(type(error).__name__)
"""

# A limit on the size of each file of the process stands in for a full volume. It lets the copy write its
# log and refuses the checkpoint that DETACH makes.
DETACH_ON_A_FULL_VOLUME = """
import os, resource, signal, sys, duckdb
database = duckdb.connect(sys.argv[1], config={"threads": 2})
database.execute("CREATE TABLE t AS SELECT range AS a, md5(range::VARCHAR) AS b FROM range(3000)")
database.execute("CHECKPOINT")
copy = sys.argv[1] + ".partial"
signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
limits = resource.getrlimit(resource.RLIMIT_FSIZE)
resource.setrlimit(resource.RLIMIT_FSIZE, (300_000, limits[1]))
database.execute(f"ATTACH '{copy}' AS backup_target")
database.execute("COPY FROM DATABASE warehouse TO backup_target")
database.execute("DETACH backup_target")
resource.setrlimit(resource.RLIMIT_FSIZE, limits)
print("log left" if os.path.exists(copy + ".wal") else "no log")
database.execute("INSERT INTO t VALUES (-1, 'after')")
print("the database works on")
with duckdb.connect(copy, read_only=True) as copied:
    print(copied.execute("SELECT count(*) FROM t").fetchone()[0], "rows with the log")
os.rename(copy, sys.argv[1] + ".renamed")
try:
    with duckdb.connect(sys.argv[1] + ".renamed", read_only=True) as copied:
        copied.execute("SELECT count(*) FROM t")
except duckdb.CatalogException:
    print("no table without it")
"""


def run(connection, sql, parameters=None):
    return connection.execute(sql, parameters).fetchall()


def child(code, *arguments):
    """Run code in a fresh process, as a second owner of the database would."""
    return subprocess.run(
        [sys.executable, "-c", code, *arguments], capture_output=True, text=True, timeout=120, check=False
    )


def lock_down(connection, directory):
    run(connection, "SET allowed_directories = ?", [[str(directory)]])
    run(connection, "SET enable_external_access = false")
    run(connection, "SET lock_configuration = true")


def connect(target):
    return duckdb.connect(target, config={"threads": 2})


@pytest.fixture(params=["file", *(["motherduck"] if MOTHERDUCK else [])])
def target(request, tmp_path):
    if request.param == "motherduck":
        return MOTHERDUCK if MOTHERDUCK.startswith("md:") else f"md:{MOTHERDUCK}"
    return str(tmp_path / "warehouse.duckdb")


@pytest.fixture
def engine(target):
    connection = connect(target)
    yield connection
    connection.close()


@pytest.fixture
def table(engine):
    """A table name of this test's own, so that runs on a shared MotherDuck database do not collide."""
    name = f"engine_{uuid4().hex}"
    yield name
    run(engine, f"DROP TABLE IF EXISTS {name}")


@pytest.fixture(params=["fresh", "checkpointed", "reopened"])
def pointer(request, target):
    """(connection, name) of a keyed table of one row, shaped like the release pointer. The row is just
    inserted, checkpointed into the database, or read back after the database was closed, as the pointer of
    a running warehouse is. MotherDuck keeps its own storage, so no CHECKPOINT is sent there."""
    name = f"engine_{uuid4().hex}"
    connection = connect(target)
    run(connection, f"CREATE TABLE {name} (slot INTEGER PRIMARY KEY, release_id VARCHAR, token BIGINT)")
    run(connection, f"INSERT INTO {name} VALUES (1, NULL, 0)")
    if request.param == "checkpointed" and not target.startswith("md:"):
        run(connection, "CHECKPOINT")
    if request.param == "reopened":
        connection.close()
        connection = connect(target)
    yield connection, name
    run(connection, f"DROP TABLE IF EXISTS {name}")
    connection.close()


@pytest.fixture
def path(tmp_path):
    return str(tmp_path / "warehouse.duckdb")


@pytest.fixture
def connection(path):
    """A file of this machine, for the behaviours that MotherDuck does not have."""
    connection = duckdb.connect(path, config={"threads": 2})
    yield connection
    connection.close()


def test_an_in_place_update_of_the_pointer_commits_beside_an_open_reader(pointer):
    engine, table = pointer
    reader = engine.cursor()
    run(reader, "BEGIN")
    run(reader, f"SELECT * FROM {table}")
    swap = f"UPDATE {table} SET release_id = ?, token = token + 1 WHERE slot = 1"
    for release in ("r1", "r2", "r3"):
        writer = engine.cursor()
        run(writer, "BEGIN")
        assert run(writer, swap, [release]) == [(1,)]
        run(writer, "COMMIT")
    assert run(reader, f"SELECT release_id FROM {table}") == [(None,)]
    run(reader, "ROLLBACK")
    assert run(engine, f"SELECT release_id, token FROM {table}") == [("r3", 3)]


def test_update_returning_on_the_keyed_row_fails_at_commit_beside_an_open_reader(pointer):
    engine, table = pointer
    reader = engine.cursor()
    run(reader, "BEGIN")
    run(reader, f"SELECT * FROM {table}")
    swap = f"UPDATE {table} SET release_id = ? WHERE slot = 1 RETURNING token"
    run(engine, swap, ["r1"])  # The first one commits: it replaces the version the reader still sees.
    writer = engine.cursor()
    run(writer, "BEGIN")
    assert run(writer, swap, ["r2"]) == [(0,)]
    with pytest.raises(duckdb.TransactionException, match="Failed to commit: write-write conflict"):
        run(writer, "COMMIT")
    # A statement that commits by itself reports its failed commit in the same words.
    with pytest.raises(duckdb.TransactionException, match="Failed to commit: write-write conflict"):
        run(engine, swap, ["r3"])
    run(reader, "ROLLBACK")


def test_a_self_assignment_writes_nothing_and_a_counter_write_fences(pointer):
    engine, table = pointer
    unchanged = f"UPDATE {table} SET release_id = release_id WHERE slot = 1"
    counter = f"UPDATE {table} SET token = token + 1 WHERE slot = 1"
    for first, second in ((unchanged, counter), (counter, unchanged)):
        one, other = engine.cursor(), engine.cursor()
        run(one, "BEGIN")
        run(other, "BEGIN")
        assert run(one, first) == [(1,)]
        assert run(other, second) == [(1,)]
        run(one, "COMMIT")
        run(other, "COMMIT")
    assert run(engine, f"SELECT token FROM {table}") == [(2,)]

    holder, writer = engine.cursor(), engine.cursor()
    run(holder, "BEGIN")
    run(writer, "BEGIN")
    run(holder, counter)
    with pytest.raises(duckdb.TransactionException, match="Conflict on update"):
        run(writer, f"UPDATE {table} SET release_id = 'r1', token = token + 1 WHERE slot = 1")
    run(writer, "ROLLBACK")
    run(holder, "COMMIT")


def test_a_stale_base_changes_no_row_and_a_stale_snapshot_conflicts(pointer):
    engine, table = pointer
    swap = (
        f"UPDATE {table} SET release_id = ?, token = token + 1 "
        "WHERE slot = 1 AND release_id IS NOT DISTINCT FROM ?"
    )
    older = engine.cursor()
    run(older, "BEGIN")
    run(older, f"SELECT * FROM {table}")
    assert run(engine, swap, ["r1", None]) == [(1,)]
    with pytest.raises(duckdb.TransactionException):
        run(older, swap, ["r2", None])
    run(older, "ROLLBACK")
    fresh = engine.cursor()
    run(fresh, "BEGIN")
    assert run(fresh, swap, ["r2", None]) == [(0,)]
    run(fresh, "COMMIT")
    assert run(engine, f"SELECT release_id, token FROM {table}") == [("r1", 1)]


def test_a_commit_that_fails_on_a_duplicate_key_leaves_no_transaction_to_roll_back(engine, table):
    run(engine, f"CREATE TABLE {table} (k INTEGER PRIMARY KEY)")
    first = engine.cursor()
    run(first, "BEGIN")
    run(first, f"INSERT INTO {table} VALUES (1)")
    run(engine, f"INSERT INTO {table} VALUES (1)")  # Commits first.
    with pytest.raises(duckdb.Error, match="duplicate key"):
        run(first, "COMMIT")
    with pytest.raises(duckdb.TransactionException, match="no transaction is active"):
        run(first, "ROLLBACK")


def test_the_commit_of_an_aborted_transaction_discards_it_without_an_error(engine, table):
    run(engine, f"CREATE TABLE {table} (a INTEGER CHECK (a > 0))")
    cursor = engine.cursor()
    run(cursor, "BEGIN")
    run(cursor, f"INSERT INTO {table} VALUES (1)")
    with pytest.raises(duckdb.ConstraintException):
        run(cursor, f"INSERT INTO {table} VALUES (0)")
    with pytest.raises(duckdb.TransactionException, match="aborted"):
        run(cursor, "SELECT 1")
    run(cursor, "COMMIT")
    assert run(engine, f"SELECT count(*) FROM {table}") == [(0,)]


def test_a_check_passes_when_it_evaluates_to_null(engine, table):
    run(engine, f"CREATE TABLE {table} (a INTEGER, CHECK (a > 0))")
    run(engine, f"INSERT INTO {table} VALUES (NULL)")
    with pytest.raises(duckdb.ConstraintException):
        run(engine, f"INSERT INTO {table} VALUES (0)")
    assert run(engine, f"SELECT count(*) FROM {table}") == [(1,)]


def test_a_transaction_that_has_read_still_sees_a_dropped_table_and_blocks_a_checkpoint(engine, table):
    other = f"engine_{uuid4().hex}"
    run(engine, f"CREATE TABLE {table} AS SELECT range AS a FROM range(10)")
    run(engine, f"CREATE TABLE {other} AS SELECT 1 AS x")
    reader, late = engine.cursor(), engine.cursor()
    run(reader, "BEGIN")
    run(reader, f"SELECT * FROM {other}")  # The first statement that reads takes the snapshot.
    run(late, "BEGIN")
    run(engine, f"DROP TABLE {table}")
    assert run(reader, f"SELECT count(*) FROM {table}") == [(10,)]
    with pytest.raises(duckdb.CatalogException):
        run(late, f"SELECT count(*) FROM {table}")  # BEGIN alone pins nothing.
    run(late, "ROLLBACK")
    with pytest.raises(duckdb.TransactionException, match="CHECKPOINT"):
        run(engine, "CHECKPOINT")
    run(reader, "ROLLBACK")
    run(engine, "CHECKPOINT")
    run(engine, f"DROP TABLE {other}")


def test_a_table_of_an_uncommitted_transaction_is_not_listed_to_others(engine, table):
    listed = "SELECT count(*) FROM duckdb_tables() WHERE table_name = ?"
    writer = engine.cursor()
    run(writer, "BEGIN")
    run(writer, f"CREATE TABLE {table} AS SELECT 1 AS a")
    assert run(writer, listed, [table]) == [(1,)]
    assert run(engine.cursor(), listed, [table]) == [(0,)]
    run(writer, "COMMIT")
    assert run(engine.cursor(), listed, [table]) == [(1,)]


def test_interrupt_ends_a_running_statement_and_does_nothing_between_statements(engine):
    cursor = engine.cursor()
    outcome = []

    def work():
        try:
            outcome.append(run(cursor, LONG_QUERY))
        except duckdb.Error as error:
            outcome.append(error)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    deadline = time.monotonic() + 120
    while thread.is_alive() and time.monotonic() < deadline:
        cursor.interrupt()  # One that comes before the statement starts is lost.
        thread.join(0.05)
    assert not thread.is_alive()
    assert isinstance(outcome[0], duckdb.InterruptException)

    cursor.interrupt()
    assert run(cursor, "SELECT 1") == [(1,)]
    run(cursor, "BEGIN")
    cursor.interrupt()
    assert run(cursor, "SELECT 2") == [(2,)]
    run(cursor, "COMMIT")


def test_a_write_returns_its_affected_rows(engine, table):
    assert run(engine, f"CREATE TABLE {table} AS SELECT range AS a FROM range(5)") == [(5,)]
    assert run(engine, f"UPDATE {table} SET a = a + 10 WHERE a < 3") == [(3,)]
    assert run(engine, f"UPDATE {table} SET a = 0 WHERE a > 100") == [(0,)]
    assert run(engine, f"INSERT INTO {table} VALUES (7), (8)") == [(2,)]
    assert run(engine, f"DELETE FROM {table} WHERE a = 4") == [(1,)]


def test_a_half_read_result_stalls_a_commit_that_checkpoints(connection):
    run(connection, "CREATE TABLE t AS SELECT range AS a FROM range(200000)")
    run(connection, "CHECKPOINT")
    run(connection, "SET checkpoint_threshold = '1KB'")
    reader = connection.cursor()

    def commit_elsewhere(remainder):
        committed = threading.Event()

        def write():
            writer = connection.cursor()
            run(writer, "BEGIN")
            run(writer, "DELETE FROM t WHERE a % 7 = ?", [remainder])
            run(writer, "COMMIT")
            writer.close()
            committed.set()

        threading.Thread(target=write, daemon=True).start()
        return committed

    reader.execute("SELECT * FROM t").fetchall()
    assert commit_elsewhere(0).wait(60)
    reader.execute("SELECT * FROM t").fetchone()
    committed = commit_elsewhere(1)
    stalled = not committed.wait(2)
    reader.fetchall()
    assert committed.wait(60)
    assert stalled


def test_a_second_process_cannot_open_an_owned_file_even_to_read(connection, path):
    result = child(SECOND_OPEN, path)
    assert result.stdout.splitlines() == ["refused True", "refused True"], result.stderr


def test_the_owners_own_file_handling_drops_the_engine_lock_but_not_the_sidecar_lock(connection, path):
    sidecar = os.open(f"{path}.lock", os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(sidecar, fcntl.LOCK_EX | fcntl.LOCK_NB)
        with open(path, "rb"):
            pass
        result = child(LOCKS_AFTER_FILE_HANDLING, path)
        assert result.stdout.splitlines() == ["the engine lock is gone", "the sidecar lock holds"], (
            result.stderr
        )
    finally:
        os.close(sidecar)


def test_a_schema_named_like_the_database_file_is_ambiguous(connection):
    run(connection, "CREATE TABLE t (a INTEGER)")
    assert run(connection, "SELECT current_database()") == [("warehouse",)]
    run(connection, "CREATE SCHEMA warehouse")
    with pytest.raises(duckdb.BinderException, match="Ambiguous reference"):
        run(connection, "SELECT * FROM warehouse.t")


def test_the_database_is_copied_beside_a_reader_under_lock_down(tmp_path):
    state = Path(os.path.realpath(tmp_path)) / "state"
    (state / "backups").mkdir(parents=True)
    connection = duckdb.connect(str(state / "warehouse.duckdb"), config={"threads": 2})
    run(connection, "CREATE TABLE t (a INTEGER PRIMARY KEY, CHECK (a >= 0))")
    run(connection, "INSERT INTO t SELECT range FROM range(1000)")
    lock_down(connection, state)
    reader = connection.cursor()
    run(reader, "BEGIN")
    run(reader, "SELECT count(*) FROM t")
    copy = state / "backups" / "warehouse.duckdb.partial"
    run(connection, f"ATTACH '{copy}' AS backup_target")
    run(connection, "COPY FROM DATABASE warehouse TO backup_target")
    run(connection, "DETACH backup_target")
    # The detached copy is one complete file: it can be renamed, without a log, while its owner runs.
    assert not Path(f"{copy}.wal").exists()
    renamed = copy.rename(copy.with_suffix(""))
    copied = duckdb.connect(str(renamed), read_only=True)
    assert run(copied, "SELECT count(*), sum(a) FROM t") == [(1000, 499500)]
    assert run(copied, "SELECT count(*) FROM duckdb_constraints() WHERE table_name = 't'") != [(0,)]
    copied.close()
    assert run(reader, "SELECT count(*) FROM t") == [(1000,)]
    run(reader, "ROLLBACK")
    connection.close()


def test_on_a_full_volume_detach_raises_nothing_and_leaves_the_copy_in_its_log(tmp_path):
    result = child(DETACH_ON_A_FULL_VOLUME, str(tmp_path / "warehouse.duckdb"))
    # A check of the copy replays the log and passes. Renamed without the log, the copy has no table.
    assert result.stdout.splitlines() == [
        "log left",
        "the database works on",
        "3000 rows with the log",
        "no table without it",
    ], result.stderr


def test_a_transaction_that_listed_the_tables_keeps_a_detached_copy_in_its_log(connection, tmp_path):
    run(connection, "CREATE TABLE t AS SELECT range AS a FROM range(1000)")
    copy = tmp_path / "copy.duckdb.partial"
    run(connection, f"ATTACH '{copy}' AS backup_target")
    run(connection, "COPY FROM DATABASE warehouse TO backup_target")
    reader = connection.cursor()
    run(reader, "BEGIN")
    run(reader, "SELECT table_name FROM duckdb_tables() WHERE database_name = current_database()")
    run(connection, "DETACH backup_target")
    assert Path(f"{copy}.wal").exists()
    run(reader, "ROLLBACK")
    assert not Path(f"{copy}.wal").exists()


def test_lock_down_refuses_new_settings_and_files_outside_the_allowed_directories(tmp_path):
    root = Path(os.path.realpath(tmp_path))
    state = root / "state"
    state.mkdir()
    (state / "inside.csv").write_text("a\n1\n")
    (root / "outside.csv").write_text("a\n1\n")
    connection = duckdb.connect(str(state / "warehouse.duckdb"))
    lock_down(connection, state)
    assert run(connection, "SELECT a FROM read_csv(?)", [str(state / "inside.csv")]) == [(1,)]
    for statement, parameters in (
        ("SELECT a FROM read_csv(?)", [str(root / "outside.csv")]),
        (f"SELECT a FROM '{state}/../outside.csv'", None),
        (f"ATTACH '{root / 'other.duckdb'}' AS other", None),
    ):
        with pytest.raises(duckdb.PermissionException):
            run(connection, statement, parameters)
    for statement in (
        "SET threads = 1",
        "SET enable_external_access = true",
        "SET allowed_directories = ['/']",
        "RESET lock_configuration",
    ):
        with pytest.raises(duckdb.InvalidInputException, match="locked"):
            run(connection, statement)
    connection.close()


def test_an_update_between_two_checks_that_share_a_column_invalidates_the_database(tmp_path):
    result = child(TWO_CHECKS_ON_ONE_COLUMN, str(tmp_path / "warehouse.duckdb"))
    assert result.stdout.splitlines() == ["InternalException", "FatalException"], result.stderr

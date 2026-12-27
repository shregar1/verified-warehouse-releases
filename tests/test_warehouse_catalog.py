import re
from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import combinations, product
from pathlib import Path

import duckdb
import pytest
import pytest_asyncio

import migrations.warehouse as catalog
from constants.layer.agent import Agent
from constants.warehouse import ExitStatus, RunAction, RunKind, RunStatus, SourceKind
from constants.warehouse.squad import SQUAD_BUILDER, Squad
from exceptions.app.warehouse.errors import StartupError
from migrations.warehouse import Catalog, inspect, migrate
from utilities.database.duckdb import DuckDBDatabaseUtility, Lane

FIRST = "0001_catalog.sql"
SECOND = "0002_extra.sql"
NOW = datetime(2026, 1, 1, 12)
LATER = datetime(2026, 1, 2, 12)
ARTIFACT = "artifact_" + "a" * 32
RELEASE = "b" * 32

# One row each table accepts. The pointer has its one row from the script.
ROWS = {
    "source_snapshot": {"id": "s1", "kind": SourceKind.FIXTURE, "scale": 0.01, "created_at": NOW},
    "artifact": {
        "id": ARTIFACT,
        "product": "daily_sales",
        "product_squad": Squad.SALES,
        "builder_squad": Squad.SALES,
        "built_by": Agent.SALES_BUILDER,
        "source_id": "s1",
        "contract": "c" * 64,
        "engine": "v1.4.4",
        "inputs": "{}",
        "run_urn": "u1",
        "build_ms": 1,
        "created_at": NOW,
        "dropped_at": None,
    },
    "evidence": {
        "artifact_id": ARTIFACT,
        "product": "daily_sales",
        "source_id": "s1",
        "contract": "c" * 64,
        "engine": "v1.4.4",
        "built_by": Agent.SALES_BUILDER,
        "verified_by": Agent.CONTRACT_VERIFIER,
        "schema_ok": True,
        "grain_ok": True,
        "reconciled": True,
        "row_count": 0,
        "fingerprint": "f",
        "run_urn": "u1",
        "verified_at": NOW,
    },
    "release": {
        "id": RELEASE,
        "sequence": 1,
        "base_id": None,
        "artifacts": "{}",
        "run_urn": "u1",
        "epoch": 0,
        "published_by": Agent.RELEASE_COORDINATOR,
        "published_at": NOW,
        "retired_at": None,
    },
    "run": {
        "urn": "u1",
        "kind": RunKind.RELEASE,
        "status": RunStatus.RUNNING,
        "requested_by": "someone",
        "requester_type": "USER",
        "agent": None,
        "squad": None,
        "products": "[]",
        "force": False,
        "request_key": None,
        "request_digest": None,
        "boot_id": "boot",
        "base_id": None,
        "release_id": None,
        "attempts": 0,
        "error_code": None,
        "detail": None,
        "created_at": NOW,
        "finished_at": None,
    },
    "run_product": {
        "run_urn": "u1",
        "product": "daily_sales",
        "product_squad": Squad.SALES,
        "requested": True,
        "requester_is_admin": False,
        "requester_squad": Squad.SALES,
        "action": RunAction.PLANNED,
        "artifact_id": None,
    },
}

ACCEPTED = [
    ("source_snapshot", {"kind": SourceKind.TPCH, "scale": 1.0}),
    ("release", {"base_id": RELEASE, "retired_at": LATER}),
    ("run", {"status": RunStatus.PUBLISHED, "finished_at": LATER, "release_id": RELEASE}),
    ("run", {"status": RunStatus.UNCHANGED, "finished_at": LATER}),
    ("run", {"status": RunStatus.FAILED, "finished_at": LATER, "error_code": "INTERNAL"}),
    ("run", {"kind": RunKind.PRUNE, "status": RunStatus.SUCCEEDED, "finished_at": LATER}),
    ("run", {"kind": RunKind.BACKUP}),
    ("run", {"kind": RunKind.INTEGRITY, "status": RunStatus.FAILED, "finished_at": LATER, "error_code": "X"}),
    ("run_product", {"action": RunAction.BUILT, "artifact_id": ARTIFACT}),
    ("run_product", {"action": RunAction.REUSED}),
    ("run_product", {"requester_is_admin": True, "requester_squad": None}),
    ("run_product", {"requested": False, "requester_squad": Squad.FULFILLMENT}),
]

# Each CHECK, broken by a wrong value and by NULL.
REFUSED = [
    ("source_snapshot", {"kind": "PARQUET"}),
    ("source_snapshot", {"kind": None}),
    ("source_snapshot", {"scale": 0.0}),
    ("source_snapshot", {"scale": None}),
    ("artifact", {"id": "artifact_" + "a" * 31}),
    ("artifact", {"id": "artifact_" + "A" * 32}),
    ("artifact", {"id": ARTIFACT + "; DROP TABLE run"}),
    ("artifact", {"id": None}),
    ("artifact", {"contract": "c" * 63}),
    ("artifact", {"contract": "z" * 64}),
    ("artifact", {"contract": None}),
    ("artifact", {"builder_squad": Squad.FULFILLMENT}),
    ("artifact", {"builder_squad": None}),
    ("artifact", {"product_squad": None}),
    ("artifact", {"built_by": Agent.JANITOR}),
    ("artifact", {"built_by": None}),
    ("evidence", {"verified_by": Agent.SALES_BUILDER}),
    ("evidence", {"verified_by": None}),
    ("evidence", {"built_by": Agent.CONTRACT_VERIFIER}),
    ("evidence", {"built_by": None}),
    ("evidence", {"schema_ok": False}),
    ("evidence", {"schema_ok": None}),
    ("evidence", {"grain_ok": False}),
    ("evidence", {"grain_ok": None}),
    ("evidence", {"reconciled": False}),
    ("evidence", {"reconciled": None}),
    ("evidence", {"row_count": -1}),
    ("evidence", {"row_count": None}),
    ("release", {"id": "b" * 31}),
    ("release", {"id": "artifact_" + "b" * 32}),
    ("release", {"id": None}),
    ("release", {"sequence": 0}),
    ("release", {"sequence": None}),
    ("release", {"published_by": Agent.JANITOR}),
    ("release", {"published_by": None}),
    ("run", {"kind": "DEPLOY"}),
    ("run", {"kind": None}),
    ("run", {"status": "DONE", "finished_at": LATER}),
    ("run", {"status": None}),
    ("run", {"release_id": RELEASE}),
    ("run", {"status": RunStatus.PUBLISHED, "finished_at": LATER}),
    ("run", {"finished_at": LATER}),
    ("run", {"status": RunStatus.UNCHANGED}),
    ("run", {"error_code": "INTERNAL"}),
    ("run", {"status": RunStatus.FAILED, "finished_at": LATER}),
    ("run", {"kind": RunKind.PRUNE, "status": "PUBLISHED", "finished_at": LATER, "release_id": RELEASE}),
    ("run", {"kind": RunKind.BACKUP, "status": RunStatus.UNCHANGED, "finished_at": LATER}),
    ("run", {"status": RunStatus.SUCCEEDED, "finished_at": LATER}),
    ("run_product", {"action": "SKIPPED"}),
    ("run_product", {"action": None}),
    ("run_product", {"requester_squad": Squad.FULFILLMENT}),
    ("run_product", {"requester_squad": None}),
    ("run_product", {"requested": None}),
    ("run_product", {"requester_is_admin": None}),
    ("run_product", {"product_squad": None}),
]

REFUSED_POINTER = [
    "UPDATE active_release SET release_id = 'r'",
    "UPDATE active_release SET moved_by = 'RELEASE_COORDINATOR'",
    "UPDATE active_release SET release_id = 'r', moved_by = 'JANITOR'",
    "UPDATE active_release SET release_id = 'r', moved_by = NULL",
    "UPDATE active_release SET release_id = NULL, moved_by = 'RELEASE_COORDINATOR'",
    "INSERT INTO active_release VALUES (2, NULL, 0, 0, 0, NULL, NULL, NULL, NULL)",
    "INSERT INTO active_release VALUES (NULL, NULL, 0, 0, 0, NULL, NULL, NULL, NULL)",
]

# The UPDATE statements of the publish, prune, run journal and fence algorithms.
PUBLISH = (
    "UPDATE active_release SET release_id = ?, sequence = sequence + 1, token = token + 1, "
    "moved_by = 'RELEASE_COORDINATOR', updated_at = ? "
    "WHERE slot = 1 AND release_id IS NOT DISTINCT FROM ? AND epoch = ?"
)
FENCE = "UPDATE active_release SET token = token + 1 WHERE slot = 1 AND epoch = ?"
TAKEOVER = (
    "UPDATE active_release SET epoch = epoch + 1, token = token + 1, holder = ?, heartbeat_at = ? "
    "WHERE slot = 1 AND epoch = ?"
)
HEARTBEAT = "UPDATE active_release SET token = token + 1, heartbeat_at = ? WHERE slot = 1 AND epoch = ?"
PUBLISHED = (
    "UPDATE run SET status = 'PUBLISHED', release_id = ?, finished_at = ? "
    "WHERE urn = ? AND status = 'RUNNING'"
)
FAILED = (
    "UPDATE run SET status = 'FAILED', error_code = ?, finished_at = ? WHERE urn = ? AND status = 'RUNNING'"
)
UNCHANGED = "UPDATE run SET status = 'UNCHANGED', finished_at = ? WHERE urn = ? AND status = 'RUNNING'"
SUCCEEDED = "UPDATE run SET status = 'SUCCEEDED', finished_at = ? WHERE urn = ? AND status = 'RUNNING'"
SETTLE = (
    "UPDATE run SET status = 'FAILED', error_code = 'INTERRUPTED', finished_at = ? "
    "WHERE status = 'RUNNING' AND boot_id <> ?"
)
PROGRESS = "UPDATE run SET status = status, base_id = ?, attempts = attempts + 1, detail = ? WHERE urn = ?"
RESULT = "UPDATE run_product SET action = ?, artifact_id = ? WHERE run_urn = ? AND product = ?"
DROPPED = "UPDATE artifact SET dropped_at = ? WHERE id = ?"
RETIRED = "UPDATE release SET retired_at = ? WHERE id = ?"

POINTER_WRITES = {
    "publish": (PUBLISH, [RELEASE, NOW, None, 0]),
    "fence": (FENCE, [0]),
    "takeover": (TAKEOVER, ["another", NOW, 0]),
    "heartbeat": (HEARTBEAT, [NOW, 0]),
}
# Design 3.2 and 3.5: the columns of the catalog in order, each with its type and whether it takes NULL.
COLUMNS = {
    "active_release": "slot INTEGER NOT NULL, release_id VARCHAR, sequence BIGINT NOT NULL, "
    "epoch BIGINT NOT NULL, token BIGINT NOT NULL, moved_by VARCHAR, holder VARCHAR, "
    "heartbeat_at TIMESTAMP, updated_at TIMESTAMP",
    "artifact": "id VARCHAR NOT NULL, product VARCHAR NOT NULL, product_squad VARCHAR NOT NULL, "
    "builder_squad VARCHAR NOT NULL, built_by VARCHAR NOT NULL, source_id VARCHAR NOT NULL, "
    "contract VARCHAR NOT NULL, engine VARCHAR NOT NULL, inputs VARCHAR NOT NULL, run_urn VARCHAR NOT NULL, "
    "build_ms BIGINT NOT NULL, created_at TIMESTAMP NOT NULL, dropped_at TIMESTAMP",
    "catalog_migration": "version VARCHAR NOT NULL, checksum VARCHAR NOT NULL, "
    "compatible_with INTEGER NOT NULL, applied_at TIMESTAMP NOT NULL",
    "evidence": "artifact_id VARCHAR NOT NULL, product VARCHAR NOT NULL, source_id VARCHAR NOT NULL, "
    "contract VARCHAR NOT NULL, engine VARCHAR NOT NULL, built_by VARCHAR NOT NULL, "
    "verified_by VARCHAR NOT NULL, schema_ok BOOLEAN NOT NULL, grain_ok BOOLEAN NOT NULL, "
    "reconciled BOOLEAN NOT NULL, row_count BIGINT NOT NULL, fingerprint VARCHAR NOT NULL, "
    "run_urn VARCHAR NOT NULL, verified_at TIMESTAMP NOT NULL",
    "release": "id VARCHAR NOT NULL, sequence BIGINT NOT NULL, base_id VARCHAR, artifacts VARCHAR NOT NULL, "
    "run_urn VARCHAR NOT NULL, epoch BIGINT NOT NULL, published_by VARCHAR NOT NULL, "
    "published_at TIMESTAMP NOT NULL, retired_at TIMESTAMP",
    "run": "urn VARCHAR NOT NULL, kind VARCHAR NOT NULL, status VARCHAR NOT NULL, "
    "requested_by VARCHAR NOT NULL, requester_type VARCHAR NOT NULL, agent VARCHAR, squad VARCHAR, "
    "products VARCHAR NOT NULL, force BOOLEAN NOT NULL, request_key VARCHAR, request_digest VARCHAR, "
    "boot_id VARCHAR NOT NULL, base_id VARCHAR, release_id VARCHAR, attempts INTEGER NOT NULL, "
    "error_code VARCHAR, detail VARCHAR, created_at TIMESTAMP NOT NULL, finished_at TIMESTAMP",
    "run_product": "run_urn VARCHAR NOT NULL, product VARCHAR NOT NULL, product_squad VARCHAR NOT NULL, "
    "requested BOOLEAN NOT NULL, requester_is_admin BOOLEAN NOT NULL, requester_squad VARCHAR, "
    "action VARCHAR NOT NULL, artifact_id VARCHAR",
    "source_snapshot": "id VARCHAR NOT NULL, kind VARCHAR NOT NULL, scale DOUBLE NOT NULL, "
    "created_at TIMESTAMP NOT NULL",
}
CHANGED = {
    "VARCHAR": "'x'",
    "BIGINT": "-1",
    "INTEGER": "-1",
    "DOUBLE": "-1",
    "BOOLEAN": "NOT {column}",
    "TIMESTAMP": "TIMESTAMP '2026-01-03'",
}


def rows(connection, sql, parameters=None):
    return connection.execute(sql, parameters).fetchall()


def add(connection, table, **changes):
    row = ROWS[table] | changes
    columns, marks = ", ".join(row), ", ".join("?" * len(row))
    rows(connection, f"INSERT INTO {table} ({columns}) VALUES ({marks})", list(row.values()))


def accepts(statement):
    try:
        statement()
    except duckdb.ConstraintException:
        return False
    return True


def values(enumeration):
    return {value for name, value in vars(enumeration).items() if name.isupper()}


@pytest.fixture
def connection(tmp_path):
    """The packaged script on a file named warehouse.duckdb."""
    connection = duckdb.connect(str(tmp_path / "warehouse.duckdb"))
    rows(connection, catalog._scripts()[FIRST])
    yield connection
    connection.close()


@pytest.mark.parametrize("table, changes", [(table, {}) for table in ROWS] + ACCEPTED)
def test_the_catalog_accepts_a_valid_row(connection, table, changes):
    add(connection, table, **changes)


def test_the_accepted_rows_cover_every_value_of_the_enumerations():
    def used(table, column):
        return {ROWS[table][column]} | {
            changes[column] for name, changes in ACCEPTED if name == table and column in changes
        }

    assert used("source_snapshot", "kind") == values(SourceKind)
    assert used("run", "kind") == values(RunKind)
    assert used("run", "status") == values(RunStatus)
    assert used("run_product", "action") == values(RunAction)


@pytest.mark.parametrize("table, changes", REFUSED)
def test_every_check_refuses_a_wrong_value_and_null(connection, table, changes):
    with pytest.raises(duckdb.ConstraintException):
        add(connection, table, **changes)


@pytest.mark.parametrize("statement", REFUSED_POINTER)
def test_the_pointer_is_one_row_moved_only_with_its_mover(connection, statement):
    with pytest.raises(duckdb.ConstraintException):
        rows(connection, statement)


@pytest.mark.parametrize("agent", sorted(values(Agent)))
def test_the_identity_rules_follow_the_agents(connection, agent):
    builder = agent in SQUAD_BUILDER.values()
    pointer = "UPDATE active_release SET release_id = 'r', moved_by = ?"

    assert accepts(lambda: add(connection, "artifact", built_by=agent)) == builder
    assert accepts(lambda: add(connection, "evidence", verified_by=agent)) == (
        agent == Agent.CONTRACT_VERIFIER
    )
    assert accepts(lambda: add(connection, "release", published_by=agent)) == (
        agent == Agent.RELEASE_COORDINATOR
    )
    assert accepts(lambda: rows(connection, pointer, [agent])) == (agent == Agent.RELEASE_COORDINATOR)


def test_every_identity_the_script_names_is_an_agent(connection):
    checks = rows(
        connection,
        "SELECT constraint_text, constraint_column_names FROM duckdb_constraints() "
        "WHERE constraint_type = 'CHECK'",
    )
    identities = {"built_by", "verified_by", "published_by", "moved_by"}
    named = {
        literal
        for text, columns in checks
        if identities & set(columns)
        for literal in re.findall(r"'([^']*)'", text)
    }
    assert named == {Agent.CONTRACT_VERIFIER, Agent.RELEASE_COORDINATOR, Agent.JANITOR, Agent.ANALYST}


def test_only_the_pointer_has_a_key_and_a_table_has_one_check_over_several_columns(connection):
    constraints = rows(
        connection, "SELECT table_name, constraint_type, constraint_column_names FROM duckdb_constraints()"
    )
    keyed = {table for table, kind, _ in constraints if kind in ("PRIMARY KEY", "UNIQUE", "FOREIGN KEY")}
    several = Counter(
        table for table, kind, columns in constraints if kind == "CHECK" and len(set(columns)) > 1
    )

    assert keyed == {"active_release"}
    assert several == {"active_release": 1, "artifact": 1, "evidence": 1, "run": 1, "run_product": 1}


def test_no_update_of_one_or_two_columns_invalidates_the_database(connection):
    for table in ROWS:
        add(connection, table)
    columns = rows(
        connection,
        "SELECT table_name, column_name, data_type FROM duckdb_columns() "
        "WHERE database_name = current_database() AND schema_name = 'main'",
    )
    assert {table for table, _, _ in columns} == {*ROWS, "active_release"}
    for table in {table for table, _, _ in columns}:
        changes = {
            column: ("NULL", CHANGED[kind].format(column=column))
            for name, column, kind in columns
            if name == table
        }
        for chosen in [*combinations(changes, 1), *combinations(changes, 2)]:
            for new_values in product(*(changes[column] for column in chosen)):
                assignments = ", ".join(map("{} = {}".format, chosen, new_values))
                rows(connection, "BEGIN")
                accepts(lambda sql=f"UPDATE {table} SET {assignments}": rows(connection, sql))
                rows(connection, "ROLLBACK")
    assert rows(connection, "SELECT count(*) FROM run") == [(1,)]


def test_every_update_of_the_design_runs_on_the_packaged_schema(connection):
    for table in ("artifact", "release", "run_product"):
        add(connection, table)
    for urn, kind, boot in (
        ("u1", RunKind.RELEASE, "boot"),
        ("u2", RunKind.RELEASE, "boot"),
        ("u3", RunKind.PRUNE, "boot"),
        ("u4", RunKind.BACKUP, "gone"),
        ("u5", RunKind.INTEGRITY, "boot"),
    ):
        add(connection, "run", urn=urn, kind=kind, boot_id=boot)

    def affected(sql, *parameters):
        rows(connection, "BEGIN")
        ((count,),) = rows(connection, sql, list(parameters))
        rows(connection, "COMMIT")
        return count

    assert affected(FENCE, 0) == 1
    assert affected(SETTLE, LATER, "boot") == 1
    assert affected(PROGRESS, None, "building", "u1") == 1
    assert affected(PUBLISH, RELEASE, NOW, None, 0) == 1
    assert affected(PUBLISH, RELEASE, NOW, None, 0) == 0  # A stale base.
    assert affected(PUBLISH, "d" * 32, NOW, RELEASE, 7) == 0  # A moved epoch.
    assert affected(RESULT, RunAction.BUILT, ARTIFACT, "u1", "daily_sales") == 1
    assert affected(PUBLISHED, RELEASE, LATER, "u1") == 1
    assert affected(FAILED, "STALE_BASE", LATER, "u1") == 0  # A run ends once.
    assert affected(UNCHANGED, LATER, "u2") == 1
    assert affected(SUCCEEDED, LATER, "u3") == 1
    assert affected(FAILED, "INTEGRITY_FAILED", LATER, "u5") == 1
    assert affected(PROGRESS, None, "settled", "u1") == 1
    assert affected(DROPPED, LATER, ARTIFACT) == 1
    assert affected(RETIRED, LATER, RELEASE) == 1
    assert affected(TAKEOVER, "another", NOW, 0) == 1
    assert affected(HEARTBEAT, LATER, 1) == 1
    assert affected(FENCE, 0) == 0  # The holder of the old epoch.
    assert affected(FENCE, 1) == 1

    assert rows(connection, "SELECT release_id, sequence, epoch, token FROM active_release") == [
        (RELEASE, 1, 1, 5)
    ]
    assert rows(connection, "SELECT urn, status FROM run ORDER BY urn") == [
        ("u1", "PUBLISHED"),
        ("u2", "UNCHANGED"),
        ("u3", "SUCCEEDED"),
        ("u4", "FAILED"),
        ("u5", "FAILED"),
    ]


@pytest.mark.parametrize("first, second", list(product(POINTER_WRITES, repeat=2)))
def test_two_overlapping_writes_of_the_pointer_never_both_succeed(connection, first, second):
    one, other = connection.cursor(), connection.cursor()
    rows(one, "BEGIN")
    rows(other, "BEGIN")
    assert rows(one, *POINTER_WRITES[first]) == [(1,)]
    with pytest.raises(duckdb.TransactionException):
        rows(other, *POINTER_WRITES[second])
    rows(other, "ROLLBACK")
    rows(one, "COMMIT")


@pytest_asyncio.fixture
async def database(tmp_path):
    database = DuckDBDatabaseUtility(tmp_path / "warehouse.duckdb")
    await database.connect()
    try:
        yield database
    finally:
        await database.disconnect()


async def history(database):
    return await database.read(
        lambda session: session.rows(
            "SELECT version, checksum, compatible_with FROM catalog_migration ORDER BY version"
        ),
        lane=Lane.CONTROL,
    )


async def tables(database):
    found = await database.read(
        lambda session: session.rows("SELECT table_name FROM duckdb_tables() ORDER BY table_name"),
        lane=Lane.CONTROL,
    )
    return [name for (name,) in found]


async def change(database, sql, parameters=None):
    await database.transaction(Lane.CONTROL, lambda session: session.execute(sql, parameters))


async def refused(database, detail):
    with pytest.raises(StartupError, match=detail) as error:
        await migrate(database)
    assert error.value.exit_status == ExitStatus.CONFIGURATION


def package(monkeypatch, second):
    """Make the build ship `second` after the packaged script."""
    scripts = {FIRST: catalog._scripts()[FIRST], SECOND: second}
    monkeypatch.setattr(catalog, "_scripts", lambda: scripts)


@pytest.mark.asyncio
async def test_an_empty_database_gets_every_script(database):
    assert await database.read(inspect) == Catalog((FIRST,), False)

    assert await migrate(database) == [FIRST]

    checksum = sha256(catalog._scripts()[FIRST].encode()).hexdigest()
    assert await history(database) == [(FIRST, checksum, 1)]
    pointer = await database.read(
        lambda session: session.one("SELECT slot, release_id, sequence, epoch, token FROM active_release")
    )
    assert pointer == (1, None, 0, 0, 0)
    assert await database.read(inspect) == Catalog((), False)


@pytest.mark.asyncio
async def test_the_catalog_has_the_columns_of_the_design(database):
    await migrate(database)

    found = await database.read(
        lambda session: session.rows(
            "SELECT table_name, column_name, data_type, is_nullable FROM duckdb_columns() "
            "WHERE database_name = current_database() AND schema_name = 'main' "
            "ORDER BY table_name, column_index"
        )
    )

    columns = {}
    for table, column, kind, nullable in found:
        columns.setdefault(table, []).append(f"{column} {kind}{'' if nullable else ' NOT NULL'}")
    assert {table: ", ".join(listed) for table, listed in columns.items()} == COLUMNS


@pytest.mark.asyncio
async def test_an_equal_history_writes_nothing(tmp_path):
    path = tmp_path / "warehouse.duckdb"

    async def start():
        database = DuckDBDatabaseUtility(path)
        await database.connect()
        try:
            return await migrate(database)
        finally:
            await database.disconnect()

    assert await start() == [FIRST]
    before = path.read_bytes(), path.stat().st_mtime_ns

    assert await start() == []

    assert (path.read_bytes(), path.stat().st_mtime_ns) == before
    assert not Path(f"{path}.wal").exists()


@pytest.mark.asyncio
async def test_a_changed_script_is_refused(database, monkeypatch):
    await migrate(database)
    before = await history(database)
    edited = {FIRST: catalog._scripts()[FIRST] + "-- edited\n"}
    monkeypatch.setattr(catalog, "_scripts", lambda: edited)

    await refused(database, "differs from the packaged SQL")

    assert await history(database) == before


@pytest.mark.asyncio
@pytest.mark.parametrize("compatible_with", [1, 2])
async def test_a_newer_catalog_is_opened_only_while_this_build_can_run_on_it(database, compatible_with):
    await migrate(database)
    await change(
        database,
        "INSERT INTO catalog_migration VALUES ('0002_later.sql', 'unknown', ?, ?)",
        [compatible_with, NOW],
    )

    if compatible_with == 1:
        assert await migrate(database) == []
    else:
        await refused(database, "needs a build with script 0002")


@pytest.mark.asyncio
@pytest.mark.parametrize("prototype", ["verified_artifact", "active_release"])
async def test_a_prototype_database_is_refused_and_left_alone(database, prototype):
    await change(database, f"CREATE TABLE {prototype} (slot INTEGER)")

    await refused(database, "prototype")

    assert await tables(database) == [prototype]


@pytest.mark.asyncio
async def test_a_database_with_other_tables_and_no_history_is_refused(database):
    await change(database, "CREATE TABLE orders (id INTEGER)")

    await refused(database, "no catalog history")

    assert await tables(database) == ["orders"]


@pytest.mark.asyncio
async def test_a_read_only_database_can_be_inspected(tmp_path):
    path = tmp_path / "warehouse.duckdb"
    owner = DuckDBDatabaseUtility(path)
    await owner.connect()
    await migrate(owner)
    await owner.disconnect()
    reader = DuckDBDatabaseUtility(path, read_only=True)
    await reader.connect()
    try:
        assert await reader.read(inspect, lane=Lane.CONTROL) == Catalog((), False)
    finally:
        await reader.disconnect()


@pytest.mark.asyncio
async def test_a_compatible_script_is_applied_without_a_backup(database, monkeypatch):
    await migrate(database)
    package(monkeypatch, "-- compatible-with: 1\nCREATE TABLE extra (a INTEGER);\n")
    backups = []

    async def backup():
        backups.append(True)

    assert await migrate(database, backup=backup) == [SECOND]

    assert backups == []
    assert [version for version, *_ in await history(database)] == [FIRST, SECOND]


@pytest.mark.asyncio
async def test_a_script_that_stops_older_builds_waits_for_a_backup(database, monkeypatch):
    await migrate(database)
    package(monkeypatch, "-- compatible-with: 2\nCREATE TABLE extra (a INTEGER);\n")
    assert await database.read(inspect) == Catalog((SECOND,), True)
    await refused(database, "needs a backup first")
    assert "extra" not in await tables(database)

    async def backup_of_a_full_volume():
        raise OSError("No space left on device")

    with pytest.raises(OSError, match="No space left"):
        await migrate(database, backup=backup_of_a_full_volume)
    assert "extra" not in await tables(database)
    assert [version for version, *_ in await history(database)] == [FIRST]

    before_backup = []

    async def backup():
        before_backup.extend(await tables(database))

    assert await migrate(database, backup=backup) == [SECOND]

    assert before_backup and "extra" not in before_backup
    assert "extra" in await tables(database)


@pytest.mark.asyncio
@pytest.mark.parametrize("compatible_with", [1, 2])
async def test_the_history_keeps_what_each_script_says_about_older_builds(
    database, monkeypatch, compatible_with
):
    await migrate(database)

    async def backup():
        pass

    with monkeypatch.context() as newer_build:
        package(newer_build, f"-- compatible-with: {compatible_with}\nCREATE TABLE extra (a INTEGER);\n")
        assert await migrate(database, backup=backup) == [SECOND]

    assert [kept for *_, kept in await history(database)] == [1, compatible_with]
    # Back to the build without the second script.
    if compatible_with == 1:
        assert await migrate(database) == []
    else:
        await refused(database, "needs a build with script 0002")


@pytest.mark.asyncio
async def test_a_new_database_and_motherduck_need_no_backup(database, monkeypatch):
    package(monkeypatch, "-- compatible-with: 2\nCREATE TABLE extra (a INTEGER);\n")
    assert await migrate(database) == [FIRST, SECOND]

    await change(database, "DELETE FROM catalog_migration WHERE version = ?", [SECOND])
    await change(database, "DROP TABLE extra")
    monkeypatch.setattr(DuckDBDatabaseUtility, "is_motherduck", property(lambda self: True))
    assert await migrate(database) == [SECOND]


@pytest.mark.asyncio
async def test_a_script_that_fails_leaves_nothing_of_itself(database, monkeypatch):
    await migrate(database)
    package(
        monkeypatch,
        "-- compatible-with: 1\nCREATE TABLE half (a INTEGER);\nINSERT INTO missing VALUES (1);\n",
    )

    with pytest.raises(duckdb.CatalogException):
        await migrate(database)

    assert "half" not in await tables(database)
    assert [version for version, *_ in await history(database)] == [FIRST]


@pytest.mark.asyncio
async def test_a_script_that_fails_keeps_the_scripts_before_it(database, monkeypatch):
    # Both are pending on the empty database, and each has a transaction of its own.
    package(monkeypatch, "-- compatible-with: 1\nINSERT INTO missing VALUES (1);\n")

    with pytest.raises(duckdb.CatalogException):
        await migrate(database)

    assert {"active_release", "catalog_migration"} <= set(await tables(database))
    assert [version for version, *_ in await history(database)] == [FIRST]


@pytest.mark.asyncio
async def test_a_script_and_its_history_row_commit_together(database, monkeypatch):
    await migrate(database)
    package(monkeypatch, "-- compatible-with: 1\nCREATE TABLE half (a INTEGER);\n")

    class StoppedClock(datetime):  # Fails while the history row is written, after the script has run.
        @classmethod
        def now(cls, tz=None):
            raise RuntimeError("no time")

    monkeypatch.setattr(catalog, "datetime", StoppedClock)

    with pytest.raises(RuntimeError, match="no time"):
        await migrate(database)

    assert "half" not in await tables(database)
    assert [version for version, *_ in await history(database)] == [FIRST]


def test_the_build_ships_the_first_script_with_its_header():
    scripts = catalog._scripts()
    assert list(scripts) == [FIRST]
    assert catalog._compatible_with(FIRST, scripts[FIRST]) == 1


@pytest.mark.parametrize(
    "sql", ["CREATE TABLE a (b INTEGER);\n", "-- compatible-with: 0\n", "-- compatible-with: 2\n"]
)
def test_a_script_says_which_builds_can_run_on_its_result(sql):
    with pytest.raises(RuntimeError, match="compatible-with"):
        catalog._compatible_with(FIRST, sql)


@pytest.mark.parametrize(
    "names", [[], ["0002_catalog.sql"], ["0001_first.sql", "0003_third.sql"], ["0001_Catalog.sql"]]
)
def test_scripts_are_numbered_from_one_without_gaps(tmp_path, monkeypatch, names):
    for name in names:
        (tmp_path / name).write_text("-- compatible-with: 1\n")
    monkeypatch.setattr(catalog, "files", lambda _: tmp_path)

    with pytest.raises(RuntimeError):
        catalog._scripts()

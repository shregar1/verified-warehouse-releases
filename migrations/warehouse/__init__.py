"""Apply numbered, immutable DuckDB scripts to the warehouse catalog, each in a transaction of its own.

A script is NNNN_name.sql and begins with `-- compatible-with: N`, the oldest code version, counted as the
number of its newest script, that can still run on the result. An applied script is never changed."""

import re
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from functools import partial
from hashlib import sha256
from importlib.resources import files
from typing import Final, NamedTuple

from constants.warehouse import ExitStatus
from exceptions.app.warehouse.errors import StartupError
from utilities.database.duckdb import DuckDBDatabaseUtility, DuckDBSession, Lane

HISTORY_TABLE: Final[str] = "catalog_migration"
# The prototype kept these tables without any history.
_PROTOTYPE_TABLES: Final[frozenset[str]] = frozenset({"verified_artifact", "active_release"})
_HEADER: Final[re.Pattern[str]] = re.compile(r"-- compatible-with: ([1-9][0-9]*)\n")
_HISTORY_DDL: Final[str] = (
    f"CREATE TABLE IF NOT EXISTS {HISTORY_TABLE} (version VARCHAR NOT NULL, checksum VARCHAR NOT NULL, "
    "compatible_with INTEGER NOT NULL, applied_at TIMESTAMP NOT NULL)"
)


class Catalog(NamedTuple):
    """The database compared with the packaged scripts."""

    pending: tuple[str, ...]  # The scripts this build would apply.
    backup_required: bool  # Whether one of them stops an older build from running on the existing catalog.


def _scripts() -> dict[str, str]:
    scripts = sorted(
        (file for file in files(__package__).iterdir() if file.name.endswith(".sql")),
        key=lambda file: file.name,
    )
    if not scripts:
        raise RuntimeError("No migration scripts were packaged")
    for version, script in enumerate(scripts, start=1):
        if not re.fullmatch(rf"{version:04d}_[a-z0-9_]+\.sql", script.name):
            raise RuntimeError(f"Expected migration {version:04d}, found {script.name}")
    return {script.name: script.read_text(encoding="utf-8") for script in scripts}


def _compatible_with(name: str, sql: str) -> int:
    header = _HEADER.match(sql)
    if header is None or int(header[1]) > int(name[:4]):
        raise RuntimeError(f"{name} must begin with a compatible-with line that names no later version")
    return int(header[1])


def _checksum(sql: str) -> str:
    return sha256(sql.encode()).hexdigest()


def _refusal(detail: str) -> StartupError:
    return StartupError(ExitStatus.CONFIGURATION, detail)


def inspect(session: DuckDBSession) -> Catalog:
    """Compare the catalog with the packaged scripts, writing nothing. Raises StartupError (exit status
    78) when this build cannot run on the database."""
    scripts = _scripts()
    tables = {
        name
        for (name,) in session.rows(
            "SELECT table_name FROM duckdb_tables() "
            "WHERE database_name = current_database() AND schema_name = 'main'"
        )
    }
    applied = []
    if HISTORY_TABLE in tables:
        applied = session.rows(
            f"SELECT version, checksum, compatible_with FROM {HISTORY_TABLE} ORDER BY version"
        )
    if not applied and tables - {HISTORY_TABLE}:
        if tables & _PROTOTYPE_TABLES:
            raise _refusal("a prototype database cannot be converted; start with a new one")
        raise _refusal("the database holds tables but no catalog history")
    recorded = [(version, checksum) for version, checksum, _ in applied]
    packaged = [(name, _checksum(sql)) for name, sql in scripts.items()]
    if recorded[: len(packaged)] != packaged[: len(recorded)]:
        raise _refusal("the catalog history differs from the packaged SQL; restore the original scripts")
    # A catalog from a newer build is opened as long as that build's scripts left it usable for this one.
    required = max((compatible for *_, compatible in applied), default=0)
    if required > len(scripts):
        raise _refusal(f"the catalog needs a build with script {required:04d}; this one is older")
    pending = tuple(scripts)[len(applied) :]
    raises_requirement = any(_compatible_with(name, scripts[name]) > required for name in pending)
    return Catalog(pending, bool(applied) and raises_requirement)


def _apply(session: DuckDBSession, name: str, sql: str) -> None:
    session.execute(_HISTORY_DDL)
    session.execute(sql)
    session.execute(
        f"INSERT INTO {HISTORY_TABLE} (version, checksum, compatible_with, applied_at) VALUES (?, ?, ?, ?)",
        [name, _checksum(sql), _compatible_with(name, sql), datetime.now(UTC).replace(tzinfo=None)],
    )


async def migrate(
    database: DuckDBDatabaseUtility, *, backup: Callable[[], Awaitable[object]] | None = None
) -> list[str]:
    """Apply the pending scripts, each in one transaction on the control lane, and return their names. An
    equal history writes nothing.

    When a pending script raises compatible-with on an existing file catalog, `backup` is awaited before
    anything changes, and the upgrade is refused without it. MotherDuck has no file to back up."""
    catalog = await database.read(inspect, lane=Lane.CONTROL)
    if catalog.backup_required and not database.is_motherduck:
        if backup is None:
            raise _refusal("upgrading this catalog needs a backup first")
        await backup()
    scripts = _scripts()
    for name in catalog.pending:
        await database.transaction(Lane.CONTROL, partial(_apply, name=name, sql=scripts[name]))
    return list(catalog.pending)

"""Offline recovery checks and session-free SQLite backup.

Import verify, copy_accounts, DB from repositories.warehouse.recovery. Obtain the repository through its dependency provider.

Class:
    None.

Method:
    verify(folder, *, read_only=False) (Any): Allow WAL replay on staging copies only. Published copies are checked read-only.
    copy_accounts(data, folder) (None): Copy accounts.

Var:
    DB (str): Named value for db.
    AUTH (Any): Named value for auth.

Example:
    >>> from repositories.warehouse.recovery import verify
    >>> from inspect import signature
    >>> 'folder' in signature(verify).parameters
    True
"""

import duckdb
import json
import sqlite3
from contextlib import closing

DB = "warehouse.duckdb"
AUTH = DB + ".auth.sqlite3"


def verify(folder, *, read_only=False):
    """Allow WAL replay on staging copies only. Published copies are checked read-only.

    Args:
        folder (Path): Directory containing the operation’s files.
        read_only (bool): Read only.

    Returns:
        Any: Release returned to the caller.

    Raises:
        FileNotFoundError: When not (folder / DB).is_file() evaluates to true.
        ValueError: No active release. No published products. Missing recovery evidence for name. Inconsistent recovery inputs for name. Failed recovery checks for name. Unverified recovery table for name. Account database integrity check failed. Recovery copy contains sessions.
    """
    if not (folder / DB).is_file():
        raise FileNotFoundError(folder / DB)
    with closing(
        duckdb.connect(str(folder / DB), read_only=read_only, config={"threads": 2})
    ) as db:
        active = db.execute("""
            SELECT r.id, r.artifacts FROM release r JOIN active_release a ON a.id=r.id WHERE a.slot=1
        """).fetchone()
        if not active:
            raise ValueError("No active release")
        release, manifest = active
        tables = json.loads(manifest)
        if not isinstance(tables, dict) or not tables:
            raise ValueError("No published products")
        # A snapshot can predate the deployed product definitions.
        [(source,)] = db.execute("SELECT id FROM source_snapshot").fetchall()
        for name, table in tables.items():
            row = db.execute(
                """
                SELECT inputs, checks FROM verified_artifact WHERE id=? AND product=? AND source=?
            """,
                [table, name, source],
            ).fetchone()
            if not row:
                raise ValueError(f"Missing recovery evidence for {name}")
            inputs, checks = map(json.loads, row)
            if not isinstance(inputs, dict) or not inputs.items() <= tables.items():
                raise ValueError(f"Inconsistent recovery inputs for {name}")
            if not all(
                checks.get(key) is True for key in ("schema", "grain", "reconciled")
            ):
                raise ValueError(f"Failed recovery checks for {name}")
            if db.table(table).count("*").fetchone()[0] != checks["rows"]:
                raise ValueError(f"Unverified recovery table for {name}")
    with closing(
        sqlite3.connect((folder / AUTH).as_uri() + "?mode=ro", uri=True)
    ) as auth:
        if auth.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Account database integrity check failed")
        auth.execute("SELECT id FROM users LIMIT 1")
        if auth.execute("SELECT 1 FROM sessions LIMIT 1").fetchone():
            raise ValueError("Recovery copy contains sessions")
    return release


def copy_accounts(data, folder):
    """Copy accounts.

    Args:
        data (Any): Input data for this operation.
        folder (Path): Directory containing the operation’s files.

    Returns:
        None.

    Raises:
        None.
    """
    with (
        closing(sqlite3.connect((data / AUTH).as_uri() + "?mode=ro", uri=True)) as src,
        closing(sqlite3.connect(folder / AUTH)) as dest,
    ):
        src.backup(dest)
        # Restoring an older snapshot must never reactivate a logged-out session.
        dest.execute("DELETE FROM sessions")
        dest.commit()

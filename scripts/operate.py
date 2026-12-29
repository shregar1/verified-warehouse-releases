"""Supervise one private, loopback-only warehouse under macOS launchd."""

import fcntl
import json
import logging
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener

import duckdb

from access import service_tokens

DB = "warehouse.duckdb"
AUTH = DB + ".auth.sqlite3"
LOCAL = build_opener(ProxyHandler({}))


def verify(folder):
    """Boot the recovery copy, replay any WAL and read every published artifact."""
    with closing(duckdb.connect(str(folder / DB), config={"threads": 2})) as db:
        release, manifest = db.execute("""
            SELECT r.id, r.artifacts FROM release r JOIN active_release a ON a.id=r.id WHERE a.slot=1
        """).fetchone()
        tables = json.loads(manifest)
        if not tables:
            raise ValueError("No published products")
        for name, table in tables.items():
            checks = db.execute("SELECT checks FROM verified_artifact WHERE id=? AND product=?",
                                [table, name]).fetchone()
            if not checks or db.table(table).count("*").fetchone()[0] != json.loads(checks[0])["rows"]:
                raise ValueError(f"Unverified recovery table for {name}")
    with closing(sqlite3.connect((folder / AUTH).as_uri() + "?mode=ro", uri=True)) as auth:
        if auth.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise ValueError("Account database integrity check failed")
        auth.execute("SELECT id FROM users LIMIT 1")
    return release


def backup(root, day):
    """Only called when the child is stopped. Publish by renaming on the same volume."""
    data, copies = root / "data", root / "backups"
    copies.mkdir(mode=0o700, exist_ok=True)
    target = copies / day
    if target.is_dir():
        return
    with TemporaryDirectory(dir=copies) as temp:
        folder = Path(temp)
        # Hold a shared POSIX lock to exclude another DuckDB writer during the copy.
        with (data / DB).open("rb") as source:
            fcntl.lockf(source, fcntl.LOCK_SH | fcntl.LOCK_NB)
            with (folder / DB).open("xb") as dest:
                shutil.copyfileobj(source, dest, length=1024 * 1024)
            wal = data / (DB + ".wal")
            if wal.exists():
                shutil.copyfile(wal, folder / wal.name)
            with (
                closing(sqlite3.connect((data / AUTH).as_uri() + "?mode=ro", uri=True)) as src,
                closing(sqlite3.connect(folder / AUTH)) as dest,
            ):
                src.backup(dest)
                # Restoring an older snapshot must never reactivate a logged-out session.
                dest.execute("DELETE FROM sessions")
                dest.commit()
        release = verify(folder)
        (folder / "release.txt").write_text(release + "\n")
        folder.rename(target)
    logging.info("Verified backup %s", day)
    generations = sorted(p for p in copies.glob("????-??-??") if (p / "release.txt").is_file())
    for old in generations[:-7]:
        shutil.rmtree(old)


def probe(reader, operator):
    def get(path, token=None):
        headers = {"Authorization": "Bearer " + token} if token else {}
        request = Request("http://127.0.0.1:8000" + path, headers=headers)
        with LOCAL.open(request, timeout=5) as response:
            return json.load(response)

    if get("/health") != {"status": "ok"}:
        raise ValueError("Unexpected health response")
    try:
        get("/release")
    except HTTPError as error:
        error.close()
        if error.code != 401:
            raise
    else:
        raise ValueError("Anonymous release read succeeded")
    if get("/auth/me", operator)["role"] != "operator":
        raise ValueError("Operator credential rejected")
    return get("/release", reader)["id"]


def supervise(root):
    stopping = Event()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: stopping.set())
    credentials = root / "credentials.json"
    if credentials.stat().st_mode & 0o077:
        raise PermissionError("Credentials must be owner-only")
    keys = json.loads(credentials.read_text())
    reader, operator = keys["WAREHOUSE_TOKEN"], keys["WAREHOUSE_OPERATOR_TOKEN"]
    service_tokens(reader, operator)
    if not operator.strip():
        raise ValueError("Missing operator credentials")
    db = root / "data" / DB
    if not db.is_file() or not (root / "data" / AUTH).is_file():
        raise FileNotFoundError("Restore both databases before starting the service")
    retry = 0
    while not stopping.is_set():
        day = datetime.now(timezone.utc).date().isoformat()
        try:
            backup(root, day)
            retry = 0
        except Exception:
            logging.exception("Backup failed. Retrying in one hour")
            retry = monotonic() + 3600
        if stopping.is_set():
            return
        child = subprocess.Popen(
            [sys.executable, "server.py", "--db", str(db), "--host", "127.0.0.1", "--port", "8000"],
            env={**os.environ, "WAREHOUSE_TOKEN": reader, "WAREHOUSE_OPERATOR_TOKEN": operator},
        )
        try:
            failures = 0
            stopping.wait(3)  # Allow the worker to bind before its first probe.
            while not stopping.is_set():
                if child.poll() is not None:
                    raise RuntimeError(f"Server exited with {child.returncode}")
                now = datetime.now(timezone.utc)
                if (retry and monotonic() >= retry) or (not retry and now.date().isoformat() != day):
                    break
                try:
                    release = probe(reader, operator)
                    failures = 0
                except Exception:
                    release = None
                    failures += 1
                    logging.warning("Readiness probe failed (%d)", failures)
                status = {"checked": now.isoformat(), "pid": child.pid, "ready": bool(release),
                          "release": release, "backup_ok": not retry, "free_bytes": shutil.disk_usage(root).free}
                temp = root / "status.tmp"
                temp.write_text(json.dumps(status) + "\n")
                temp.replace(root / "status.json")
                if failures >= 3:
                    raise RuntimeError("Failed three consecutive readiness checks")
                for _ in range(10 if failures else 60):
                    if stopping.wait(1) or child.poll() is not None:
                        break
        finally:
            if child.poll() is None:
                child.terminate()
                try:
                    child.wait(timeout=90)
                except subprocess.TimeoutExpired:
                    child.kill()
                    child.wait()


if __name__ == "__main__":
    os.umask(0o077)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    root = Path.cwd().parent
    with (root / "supervisor.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        supervise(root)

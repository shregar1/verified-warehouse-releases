"""Supervise one private, loopback-only warehouse under macOS launchd.

Import backup, probe, supervise from scripts.operate.

Class:
    None.

Method:
    backup(root, day) (None): Only called when the child is stopped. Publish by renaming on the same volume.
    probe(reader, operator, *, fingerprint) (Any): Verify health, anonymous denial, operator identity and the published release.
    supervise(root) (None): Start the warehouse worker and coordinate probes, backups and shutdown.

Var:
    LOCAL (Any): Named value for local.

Example:
    >>> from scripts.operate import backup
    >>> from inspect import signature
    >>> 'root' in signature(backup).parameters
    True
"""

import fcntl
import json
import logging
import os
import secrets
import shutil
import signal
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic
from urllib.error import HTTPError
from urllib.request import HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import uuid4

from configurations.auth import service_tokens
from configurations.transport import local_tls
from dependencies.utility import UtilityDependency
from repositories.warehouse.recovery import AUTH, DB, copy_accounts, verify
from utilities.hmac import KEY_ENV

LOCAL = build_opener(ProxyHandler({}))


def backup(root, day):
    """Only called when the child is stopped. Publish by renaming on the same volume.

    Args:
        root (Path): Base directory for related files.
        day (Any): Day.

    Returns:
        None.

    Raises:
        ValueError: Backup release marker does not match the active release.
    """
    data, copies = root / "data", root / "backups"
    copies.mkdir(mode=0o700, exist_ok=True)
    target = copies / day
    if target.is_dir():
        expected = (target / "release.txt").read_text().strip()
        if verify(target, read_only=True) != expected:
            raise ValueError("Backup release marker does not match the active release")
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
            copy_accounts(data, folder)
        release = verify(folder)
        (folder / "release.txt").write_text(release + "\n")
        folder.rename(target)
    logging.info("Verified backup %s", day)
    generations = sorted(p for p in copies.glob("????-??-??") if (p / "release.txt").is_file())
    for old in generations[:-7]:
        shutil.rmtree(old)


def probe(reader, operator, *, fingerprint):
    """Verify health, anonymous denial, operator identity and the published release.

    Args:
        reader (Any): Reader.
        operator (Any): Operator.
        fingerprint (str): Fingerprint.

    Returns:
        Any: Probe result.

    Raises:
        ValueError: Unexpected health response. Anonymous release read succeeded. Operator credential rejected.
    """
    context = local_tls()
    scheme = "https" if context else "http"
    opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context)) if context else LOCAL

    def get(path, token=None):
        """Get operate.

        Args:
            path (str | Path): Location of the target resource.
            token (Any): Token associated with the operation.

        Returns:
            Any: Get result.

        Raises:
            ValueError: Invalid API response.
        """
        headers = {"Authorization": "Bearer " + token} if token else {}
        headers["X-Device-Fingerprint"] = fingerprint
        headers["X-Reference-ID"] = uuid4().hex
        request = Request(f"{scheme}://127.0.0.1:8000" + path, headers=headers)
        with opener.open(request, timeout=5) as response:
            body = json.load(response)
            urn = response.headers.get("X-Transaction-URN")
            if not urn or body.get("status") != "SUCCESS" or body.get("transactionUrn") != urn:
                raise ValueError("Invalid API response")
            return body["data"]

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
    """Start the warehouse worker and coordinate probes, backups and shutdown.

    Args:
        root (Path): Base directory for related files.

    Returns:
        None.

    Raises:
        PermissionError: Credentials must be owner-only.
        ValueError: Missing operator credentials.
        FileNotFoundError: Restore both databases before starting the service.
        RuntimeError: Server exited with child.returncode. Failed three consecutive readiness checks.
    """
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
    production = os.getenv("WAREHOUSE_ENV") == "production"
    if not production:
        os.environ.setdefault(KEY_ENV, secrets.token_hex(32))
    signer = UtilityDependency("device_hmac").get().from_env(production=production)
    probe_device = signer.issue()
    if not production:
        # Share a credential with the paired local proxy, never the signing key.
        with TemporaryDirectory(dir=root) as private:
            device = Path(private) / "swagger-device"
            device.write_text(signer.issue())
            device.chmod(0o600)
            device.replace(root / "swagger-device")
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
            [sys.executable, "main.py", "--db", str(db), "--host", "127.0.0.1", "--port", "8000"],
            env={
                **os.environ,
                "WAREHOUSE_TOKEN": reader,
                "WAREHOUSE_OPERATOR_TOKEN": operator,
                "WAREHOUSE_SERVICE_LOG": str(root / "logs/service.log"),
            },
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
                    release = probe(reader, operator, fingerprint=probe_device)
                    failures = 0
                except Exception:
                    release = None
                    failures += 1
                    logging.warning("Readiness probe failed (%d)", failures)
                status = {
                    "checked": now.isoformat(),
                    "pid": child.pid,
                    "ready": bool(release),
                    "release": release,
                    "backup_ok": not retry,
                    "free_bytes": shutil.disk_usage(root).free,
                }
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
    root = Path.cwd().parent
    logging.basicConfig(
        level=logging.INFO,
        handlers=[UtilityDependency("private_log")(root / "logs/supervisor.log")],
        format="%(asctime)s %(levelname)s %(message)s",
    )
    with (root / "supervisor.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        supervise(root)

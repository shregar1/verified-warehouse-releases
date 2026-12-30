import logging
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.watchdog import check, heartbeat
from tests.scripts.abstraction import IScriptTest
from utilities.operational_logs import private_log


class MonitorTests(IScriptTest, unittest.TestCase):
    def test_readiness(self):
        now = datetime.now(timezone.utc)
        good = dict(checked=now.isoformat(), ready=True, release="live", free_bytes=100)
        check(good, now, 50)
        for change in (
            dict(checked=(now - timedelta(seconds=181)).isoformat()),
            dict(ready=False),
            dict(release=None),
            dict(free_bytes=49),
        ):
            with self.assertRaises(ValueError):
                check({**good, **change}, now, 50)

    def test_heartbeat_requires_https(self):
        with patch("scripts.watchdog.build_opener") as opener:
            with self.assertRaises(ValueError):
                heartbeat("http://example.org/secret")
            opener.assert_not_called()
            opener.return_value.open.return_value.__enter__.return_value.status = 204
            heartbeat("https://example.org/secret")
            opener.return_value.open.assert_called_once()

    def test_rotation_and_permissions(self):
        with TemporaryDirectory() as folder:
            handler = private_log(Path(folder) / "service.log", max_bytes=50, copies=2)
            try:
                for i in range(20):
                    handler.emit(logging.makeLogRecord({"msg": f"{i} " + "x" * 30}))
            finally:
                handler.close()
            files = list(Path(folder).iterdir())
            self.assertEqual(len(files), 3)
            for file in files:
                self.assertEqual(file.stat().st_mode & 0o777, 0o600)

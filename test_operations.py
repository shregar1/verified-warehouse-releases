import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from accounts import Accounts
from scripts.operate import AUTH, DB, backup, verify
from warehouse import Warehouse


class OperationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        data = self.root / "data"
        data.mkdir()
        with closing(Warehouse(data / DB, 0.01)) as wh:
            self.release = wh.publish(wh.build(wh.active(), ())).id
        self.accounts = Accounts(data / AUTH)
        self.copies = self.root / "backups"

    def test_recovery_preserves_users_and_never_revives_sessions(self):
        with self.accounts.connection() as db:
            db.execute("INSERT INTO users VALUES (1, 'alice', 'reader', X'00', X'00')")
            db.execute("INSERT INTO sessions VALUES (X'01', 1, 9999999999)")
        backup(self.root, "2026-12-01")
        folder = self.copies / "2026-12-01"
        self.assertEqual(verify(folder), self.release)
        with closing(sqlite3.connect(folder / AUTH)) as db:
            self.assertEqual(db.execute("SELECT username FROM users").fetchall(), [("alice",)])
            self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone(), (0,))
        with self.accounts.connection() as db:
            self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone(), (1,))
        with patch("scripts.operate.verify", side_effect=ValueError("bad snapshot")):
            with self.assertRaises(ValueError):
                backup(self.root, "2026-12-02")
        self.assertEqual(list(self.copies.iterdir()), [folder])
        self.assertEqual(verify(folder), self.release)

    def test_retention_and_same_day_retry(self):
        for day in range(1, 9):
            backup(self.root, f"2026-12-{day:02}")
        self.assertEqual(len(list(self.copies.iterdir())), 7)
        self.assertFalse((self.copies / "2026-12-01").exists())
        with patch("scripts.operate.verify") as checked:
            backup(self.root, "2026-12-08")
            checked.assert_not_called()

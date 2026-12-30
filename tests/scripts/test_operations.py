"""Test operations behavior.

Run these cases with python -m unittest tests.scripts.test_operations.

Class:
    OperationTests: Exercise operation behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import duckdb
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts.operate import AUTH, DB, backup, verify
from services.accounts import Accounts
from services.warehouse import Warehouse
from tests.scripts.abstraction import IScriptTest


class OperationTests(IScriptTest, unittest.TestCase):
    """Exercise operation behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        test_recovery_preserves_users_and_never_revives_sessions() (None): Verify that recovery preserves users and never revives sessions.
        test_retention_and_same_day_retry() (None): Verify that retention and same day retry.
        test_incomplete_daily_copy_is_preserved_and_reported() (None): Verify that incomplete daily copy is preserved and reported.
        test_reuse_checks_marker_and_sessions() (None): Verify that reuse checks marker and sessions.
        test_reuse_rejects_inconsistent_evidence_even_when_counts_match() (None): Verify that reuse rejects inconsistent evidence even when counts match.

    Example:
        None.
    """

    def setUp(self):
        """Prepare isolated fixtures for each test.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        data = self.root / "data"
        data.mkdir()
        with closing(Warehouse(data / DB, 0.01)) as wh:
            self.release = wh.publish(wh.build(wh.active(), ())).id
        self.accounts = Accounts(data / AUTH)
        self.copies = self.root / "backups"

    def test_recovery_preserves_users_and_never_revives_sessions(self):
        """Verify that recovery preserves users and never revives sessions.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.accounts.connection() as db:
            db.execute("INSERT INTO users (id,username,user_type_id,salt,verifier) VALUES (1, 'alice', 1, X'00', X'00')")
            db.execute("INSERT INTO sessions (digest,user_id,expires) VALUES (X'01', 1, 9999999999)")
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
        """Verify that retention and same day retry.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for day in range(1, 9):
            backup(self.root, f"2026-12-{day:02}")
        self.assertEqual(len(list(self.copies.iterdir())), 7)
        self.assertFalse((self.copies / "2026-12-01").exists())
        folder = self.copies / "2026-12-08"
        with closing(Warehouse(self.root / "data" / DB, 0.01)) as wh:
            self.assertNotEqual(wh.publish(wh.build(wh.active(), ())).id, self.release)
        with patch("scripts.operate.verify", wraps=verify) as checked:
            backup(self.root, folder.name)
            checked.assert_called_once_with(folder, read_only=True)
        self.assertEqual(verify(folder), self.release)

    def test_incomplete_daily_copy_is_preserved_and_reported(self):
        """Verify that incomplete daily copy is preserved and reported.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        backup(self.root, "2026-12-01")
        folder = self.copies / "2026-12-02"
        folder.mkdir()
        with self.assertRaises(FileNotFoundError):
            backup(self.root, folder.name)
        self.assertEqual(list(folder.iterdir()), [])
        self.assertEqual(verify(self.copies / "2026-12-01"), self.release)

    def test_reuse_checks_marker_and_sessions(self):
        """Verify that reuse checks marker and sessions.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        folder = self.copies / "2026-12-01"
        backup(self.root, folder.name)
        marker = folder / "release.txt"
        marker.write_text("wrong")
        with self.assertRaisesRegex(ValueError, "marker"):
            backup(self.root, folder.name)
        self.assertEqual(marker.read_text(), "wrong")
        marker.write_text(self.release)
        with Accounts(folder / AUTH).connection() as db:
            db.execute("INSERT INTO users (id,username,user_type_id,salt,verifier) VALUES (1, 'alice', 1, X'00', X'00')")
            db.execute("INSERT INTO sessions (digest,user_id,expires) VALUES (X'01', 1, 9999999999)")
        with self.assertRaisesRegex(ValueError, "sessions"):
            backup(self.root, folder.name)

    def test_reuse_rejects_inconsistent_evidence_even_when_counts_match(self):
        """Verify that reuse rejects inconsistent evidence even when counts match.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for day, change in enumerate((
            "source='other'",
            """inputs='{"line_financials":"missing"}'""",
            """checks=json_merge_patch(checks, '{"grain":false}')""",
        ), 1):
            with self.subTest(change=change):
                folder = self.copies / f"2026-12-{day:02}"
                backup(self.root, folder.name)
                with closing(duckdb.connect(str(folder / DB))) as db:
                    db.execute(f"UPDATE verified_artifact SET {change} WHERE product='daily_region_sales'")
                with self.assertRaisesRegex(ValueError, "daily_region_sales"):
                    backup(self.root, folder.name)

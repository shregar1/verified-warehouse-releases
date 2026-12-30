"""Test records behavior.

Run these cases with python -m unittest tests.migrations.test_records.

Class:
    RecordTests: Exercise record behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock
from uuid import UUID

from app import Application
from models.record import Record
from repositories.accounts import AccountRepository
from scripts.client import ReferenceClient as TestClient
from services.warehouse import Warehouse
from tests.migrations.abstraction import IMigrationTest


class RecordTests(IMigrationTest, unittest.TestCase):
    """Exercise record behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        test_account_migration_keeps_existing_sessions_and_sequence() (None): Verify that account migration keeps existing sessions and sequence.
        test_envelope_contract_and_http_errors() (None): Verify that envelope contract and http errors.
        test_crash_after_initialization_and_product_columns() (None): Verify that crash after initialization and product columns.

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
        self.root = Path(self.enterContext(TemporaryDirectory()))

    def test_account_migration_keeps_existing_sessions_and_sequence(self):
        """Verify that account migration keeps existing sessions and sequence.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        path = self.root / "accounts.db"
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                CREATE TABLE users(id INTEGER PRIMARY KEY AUTOINCREMENT,username TEXT UNIQUE,
                                   role TEXT,salt BLOB,verifier BLOB);
                CREATE TABLE sessions(digest BLOB PRIMARY KEY,user_id INTEGER REFERENCES users(id)
                                      ON DELETE CASCADE,expires INTEGER);
                CREATE TABLE revoked(digest BLOB PRIMARY KEY,expires INTEGER);
                INSERT INTO users VALUES(3,'old','operator',X'01',X'02'),(9,'gone','reader',X'01',X'02');
                DELETE FROM users WHERE id=9;
                INSERT INTO sessions VALUES(X'03',3,9999999999);
                INSERT INTO revoked VALUES(X'04',9999999999);
            """)
        repo = AccountRepository(path)
        identity = repo.identity(bytes([3]), 10)
        self.assertEqual(identity[:3], ("old", "operator", 3))
        self.assertEqual(UUID(identity[3]).version, 4)
        self.assertEqual(identity[4], 2)
        self.assertEqual(AccountRepository(path).identity(bytes([3]), 10), identity)
        self.assertTrue(repo.revoked(bytes([4]), 10))
        with repo.connection() as db:
            self.assertEqual(
                db.execute("SELECT code FROM user_type_lk ORDER BY id").fetchall(),
                [("reader",), ("operator",)],
            )
            for table in ("user_type_lk", "users", "sessions", "revoked"):
                row = db.execute(
                    f"SELECT urn,created_at,updated_at,is_deleted,metadata FROM {table}"
                ).fetchone()
                self.assertEqual(UUID(row[0]).version, 4)
                self.assertEqual(row[1], row[2])
                self.assertEqual(row[3:], (0, "{}"))
            with self.assertRaises(sqlite3.IntegrityError):
                db.execute("UPDATE users SET user_type_id=88")
            db.execute("INSERT INTO users(username,user_type_id,salt,verifier) VALUES('fresh',1,X'01',X'02')")
            self.assertGreater(db.execute("SELECT max(id) FROM users").fetchone()[0], 9)
            db.execute("UPDATE user_type_lk SET is_deleted=1 WHERE code='operator'")
        self.assertIsNone(repo.identity(bytes([3]), 10))
        self.assertIsNone(repo.credentials("old"))

    def test_envelope_contract_and_http_errors(self):
        """Verify that envelope contract and http errors.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        app = Application(Mock(path=str(self.root / "db")), "reader", "operator")
        with TestClient(app) as c:
            for response, code, key in [
                (c.get("/health", headers={"X-Reference-ID": "client-1"}), 200, "HEALTH_SUCCESS"),
                (c.get("/auth/me"), 401, "UNAUTHORIZED"),
                (
                    c.get("/products/unknown", headers={"Authorization": "Bearer reader"}),
                    404,
                    "UNKNOWN_PRODUCT",
                ),
                (c.post("/auth/login", json={}), 422, "UNPROCESSABLE_ENTITY"),
            ]:
                body = response.json()
                self.assertEqual(response.status_code, code)
                self.assertEqual(body["transactionUrn"], response.headers["x-transaction-urn"])
                self.assertEqual(body["referenceUrn"], response.headers["x-reference-urn"])
                self.assertEqual(body["status"], "FAILED" if code >= 400 else "SUCCESS")
                self.assertEqual(body["responseKey"], key)
                self.assertEqual(body["data"], {} if code >= 400 else {"status": "ok"})
                if code == 200:
                    self.assertEqual(body["referenceUrn"], "client-1")
                    self.assertNotEqual(body["referenceUrn"], body["transactionUrn"])

    def test_crash_after_initialization_and_product_columns(self):
        """Verify that crash after initialization and product columns.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        path = self.root / "initial.duckdb"
        subprocess.run(
            [
                sys.executable,
                "-c",
                "from services.warehouse import Warehouse; import os,sys; w=Warehouse(sys.argv[1],.01); os._exit(0)",
                str(path),
            ],
            check=True,
            timeout=60,
        )
        with closing(Warehouse(path, 0.01)) as w:
            w.publish(w.build(w.active(), ()))
            with w.connection() as db:
                tables = db.execute("""SELECT table_name,list(column_name) FROM duckdb_columns()
                    WHERE database_name=current_database() AND schema_name='main' GROUP BY table_name""").fetchall()
                self.assertGreaterEqual(len(tables), 16)
                for table, columns in tables:
                    self.assertTrue(Record.model_fields.keys() <= set(columns), table)
                self.assertEqual(db.execute("SELECT count(distinct urn) FROM region").fetchone()[0], 5)
            self.assertEqual(len(w.reader().sample("monthly_commercial_summary")[0]), 4)

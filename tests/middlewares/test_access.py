"""Test access behavior.

Run these cases with python -m unittest tests.middlewares.test_access.

Class:
    AccessTests: Exercise access behavior.

Method:
    bearer(token) (dict): Return bearer.

Var:
    None.

Example:
    None.
"""

import asyncio
import os
import sqlite3
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Lock
from unittest.mock import Mock, patch

from httpx2 import ASGITransport, AsyncClient

from app import Application
from configurations.security import SecurityPolicy
from exceptions.warehouse import ContractError, PublicationError
from middlewares.access import MAX_BODY
from scripts.client import ReferenceClient as TestClient
from services.accounts import SESSION_SECONDS
from tests.middlewares.abstraction import IMiddlewareTest


def bearer(token):
    """Return bearer.

    Args:
        token (Any): Token associated with the operation.

    Returns:
        dict: Bearer result.

    Raises:
        None.
    """
    return {"Authorization": f"Bearer {token}"}


class AccessTests(IMiddlewareTest, unittest.IsolatedAsyncioTestCase):
    """Exercise access behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        start() (Any): Start access tests.
        login(client) (Any): Return login for AccessTests.
        test_fail_closed_and_separate_roles() (None): Verify that fail closed and separate roles.
        test_session_storage_reopen_logout_expiry_and_removal() (None): Verify that session storage reopen logout expiry and removal.
        test_operator_and_invalid_login() (None): Verify that operator and invalid login.
        test_size_limits() (None): Verify that size limits.
        test_rolling_budgets_and_retry() (None): Verify that rolling budgets and retry.
        test_invalid_request_limits() (None): Reject nonpositive and noninteger limits.
        test_local_reader_budget() (None): Isolate benchmark reads without changing other budgets.
        test_admission_during_a_stalled_body() (None): Reject excess requests and recover after cancellation.
        test_admission_after_handler_failure() (None): Return the slot even on an unexpected exception.
        test_errors_and_health_hide_internals() (None): Verify that errors and health hide internals.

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
        folder = self.enterContext(TemporaryDirectory())
        self.warehouse = Mock(
            path=str(Path(folder) / "db"), admission_lock=Lock(), active_refreshes=set(), batch_full=False
        )
        self.clock = Mock(return_value=0)
        self.client = self.start()
        self.admin = bearer("operator")
        self.user = {"username": "test.user", "password": "local test only!"}

    def start(self):
        """Start access tests.

        Args:
            None.

        Returns:
            Any: Start result for AccessTests.

        Raises:
            None.
        """
        return self.enterContext(TestClient(Application(self.warehouse, "read", "operator", clock=self.clock),
                                            raise_server_exceptions=False))

    def login(self, client):
        """Return login for AccessTests.

        Args:
            client (Any): Client used to communicate with the underlying service.

        Returns:
            Any: Login result for AccessTests.

        Raises:
            None.
        """
        response = client.post("/auth/login", json=self.user)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["cache-control"], "no-store")
        return response.json()["data"]["access_token"]

    def test_fail_closed_and_separate_roles(self):
        """Verify that fail closed and separate roles.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for token in (None, " ", " operator "):
            with self.assertRaises(ValueError):
                Application(self.warehouse, token, "operator")
        for method, url in [("POST", "/refresh"), ("POST", "/auth/users"), ("DELETE", "/auth/users/user")]:
            self.assertEqual(self.client.request(method, url).status_code, 401)
            self.assertEqual(self.client.request(method, url, headers=bearer("read")).status_code, 403)
        self.warehouse.prune.assert_not_called()
        self.assertEqual(self.client.get("/products", headers=bearer("read")).status_code, 200)
        self.assertEqual(self.client.post("/auth/logout", headers=self.admin).status_code, 400)

    def test_session_storage_reopen_logout_expiry_and_removal(self):
        """Verify that session storage reopen logout expiry and removal.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        response = self.client.post("/auth/users", headers=self.admin, json=self.user)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["data"], {"username": self.user["username"], "role": "reader"})
        self.assertEqual(self.client.post("/auth/users", headers=self.admin, json=self.user).status_code, 409)
        token = self.login(self.client)
        reopened = self.start()
        auth = bearer(token)
        self.assertEqual(reopened.get("/auth/me", headers=auth).json()["data"], response.json()["data"])
        self.assertEqual(reopened.post("/refresh", json={}, headers=auth).status_code, 403)
        path = Path(self.warehouse.path + ".auth.sqlite3")
        self.assertEqual(os.stat(path).st_mode & 0o077, 0)
        with closing(sqlite3.connect(path)) as db:
            stored = db.execute("SELECT salt, verifier, digest FROM users, sessions").fetchone()
            self.assertEqual([len(value) for value in stored], [16, 32, 32])
        for secret in (self.user["password"], token):
            self.assertNotIn(secret.encode(), path.read_bytes())
        self.assertEqual(reopened.post("/auth/logout", headers=auth).status_code, 200)
        self.assertEqual(self.client.get("/auth/me", headers=auth).status_code, 401)
        other = bearer(self.login(reopened))
        with patch("services.accounts.time", return_value=2**34 + SESSION_SECONDS):
            self.assertEqual(reopened.get("/auth/me", headers=other).status_code, 401)
        self.assertEqual(reopened.delete("/auth/users/test.user", headers=self.admin).status_code, 200)
        self.assertEqual(self.client.get("/auth/me", headers=other).status_code, 401)

    def test_operator_and_invalid_login(self):
        """Verify that operator and invalid login.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        account = {**self.user, "role": "operator"}
        self.assertEqual(self.client.post("/auth/users", headers=self.admin, json=account).status_code, 201)
        wrong = self.client.post("/auth/login", json={**self.user, "password": "not the password"})
        missing = self.client.post("/auth/login", json={**self.user, "username": "unknown"})
        self.assertEqual((wrong.status_code, wrong.json()["responseMessage"]), (401, missing.json()["responseMessage"]))
        self.assertEqual(missing.status_code, 401)
        auth = bearer(self.login(self.client))
        self.assertEqual(self.client.get("/auth/me", headers=auth).json()["data"]["role"], "operator")
        self.assertEqual(self.client.delete("/auth/users/test.user", headers=auth).status_code, 409)
        self.assertEqual(self.client.post("/auth/users", headers=auth, json=self.user).status_code, 409)

    def test_size_limits(self):
        """Verify that size limits.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for content in (b"x" * (MAX_BODY + 1), iter([b" " * MAX_BODY, b"{}"])):
            response = self.client.post("/refresh", headers={**self.admin, "Content-Type": "application/json"},
                                        content=content)
            self.assertEqual(response.status_code, 413, response.text)
            self.assertEqual(response.headers["cache-control"], "no-store")
        for products in (["line_financials"] * 33, ["a" * 65]):
            response = self.client.post("/refresh", headers=self.admin, json={"products": products})
            self.assertEqual(response.status_code, 422)
        self.warehouse.prune.assert_not_called()

    def test_rolling_budgets_and_retry(self):
        """Verify that rolling budgets and retry.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        self.warehouse.publish.return_value = Mock(id="ok", artifacts={})
        for _ in range(10):
            self.assertEqual(self.client.post("/refresh", json={}, headers=self.admin).status_code, 200)
            self.assertEqual(self.client.post("/auth/login", json={}).status_code, 422)
        for path in ("/refresh", "/auth/login"):
            response = self.client.post(path, json={}, headers=self.admin)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(response.headers["retry-after"], "60")
        self.assertEqual(self.warehouse.prune.call_count, 10)
        self.assertEqual(self.client.get("/health").json()["data"], {"status": "ok"})
        self.clock.return_value = 60
        self.assertEqual(self.client.post("/refresh", json={}, headers=self.admin).status_code, 200)

    def test_invalid_request_limits(self):
        """Reject nonpositive and noninteger limits.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for limit in (0, -1, True, 1.5, "2"):
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "max_in_flight"):
                Application(self.warehouse, "read", "operator", max_in_flight=limit)
            with self.subTest(limit=limit), self.assertRaisesRegex(ValueError, "read_limit"):
                Application(self.warehouse, "read", read_limit=limit)
        with self.assertRaisesRegex(ValueError, "production"):
            Application(self.warehouse, "read", policy=SecurityPolicy(production=True), read_limit=500)

    def test_local_reader_budget(self):
        """Isolate benchmark reads without changing other budgets.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        app = Application(self.warehouse, "read", "operator", read_limit=1, clock=self.clock)
        with TestClient(app) as client:
            self.assertEqual(client.get("/products").status_code, 401)
            self.assertEqual(client.get("/products", headers=bearer("read")).status_code, 200)
            denied = client.get("/products", headers=bearer("read"))
            self.assertEqual(denied.status_code, 429)
            self.assertEqual(denied.headers["retry-after"], "60")
            self.assertNotIn("connection", denied.headers)
            self.assertEqual(client.get("/products", headers=self.admin).status_code, 200)
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.post("/refresh", headers=bearer("read"), json={}).status_code, 403)
            self.clock.return_value = 60
            self.assertEqual(client.get("/products", headers=bearer("read")).status_code, 200)

    async def test_admission_during_a_stalled_body(self):
        """Reject excess requests and recover after cancellation.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        reading = asyncio.Event()

        async def stalled_body():
            """Signal when the application has admitted the request and started reading.

            Args:
                None.

            Returns:
                AsyncIterator[bytes]: Partial JSON request body.

            Raises:
                None.
            """
            yield b"{"
            reading.set()
            await asyncio.Event().wait()

        app = Application(self.warehouse, "read", "operator", max_in_flight=1)
        headers = {"X-Device-Fingerprint": self.client.headers["X-Device-Fingerprint"],
                   "X-Reference-ID": "pending", "Content-Type": "application/json"}
        async with app.router.lifespan_context(app), AsyncClient(
            transport=ASGITransport(app), base_url="http://testserver", headers=headers
        ) as client:
            pending = asyncio.create_task(client.post("/refresh", headers=self.admin, content=stalled_body()))
            try:
                await asyncio.wait_for(reading.wait(), 5)
                busy = await client.get("/health", headers={"X-Reference-ID": "busy"})
                self.assertEqual((busy.status_code, busy.json()["responseKey"]), (503, "SERVER_BUSY"))
                self.assertEqual(busy.headers["retry-after"], "1")
                self.assertEqual(busy.headers["cache-control"], "no-store")
                self.assertNotIn("connection", busy.headers)
                self.assertEqual(busy.headers["x-reference-id"], "busy")
                self.assertEqual(busy.json()["referenceUrn"], "busy")
                self.assertEqual(busy.headers["x-transaction-id"], busy.json()["transactionUrn"])
                for field, value in (
                    ("Content-Length", "1"), ("Transfer-Encoding", "chunked"),
                    ("Expect", "100-continue"), ("Upgrade", "websocket"), ("Connection", "close"),
                ):
                    retry = await client.get("/health", headers={field: value})
                    self.assertEqual(retry.status_code, 503)
                    self.assertEqual(retry.headers["connection"], "close")
                    self.assertNotEqual(retry.json()["transactionUrn"], busy.json()["transactionUrn"])
                self.assertEqual((await client.post("/refresh", headers=self.admin, json={})).headers["connection"], "close")
                forged = await client.get("/health", headers={"X-Device-Fingerprint": "bogus"})
                self.assertEqual(forged.status_code, 400)
                self.assertEqual(self.client.get("/health").status_code, 200)
            finally:
                pending.cancel()
                with self.assertRaises(asyncio.CancelledError):
                    await pending
            self.warehouse.prune.assert_not_called()
            self.assertEqual((await client.get("/health")).status_code, 200)

    def test_admission_after_handler_failure(self):
        """Return the slot even on an unexpected exception.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        app = Application(self.warehouse, "read", "operator", max_in_flight=1)
        with TestClient(app, raise_server_exceptions=False) as client:
            with patch.object(self.warehouse, "active", side_effect=RuntimeError("boom")):
                self.assertEqual(client.get("/health").status_code, 500)
            self.assertEqual(client.get("/health").status_code, 200)

    def test_errors_and_health_hide_internals(self):
        """Verify that errors and health hide internals.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        private = "internal-private-value"
        self.warehouse.reader.side_effect = PublicationError(private)
        self.warehouse.prune.side_effect = ContractError(private)
        self.warehouse.active.side_effect = RuntimeError(private)
        with self.assertLogs("services.releases"):
            responses = [self.client.get("/release", headers=self.admin),
                         self.client.post("/refresh", headers=self.admin, json={}),
                         self.client.get("/health"),
                         self.client.post("/auth/login", json={"password": private}),
                         self.client.get("/products")]
        self.assertEqual([r.status_code for r in responses], [503, 500, 500, 422, 401])
        for response in responses:
            self.assertNotIn(private, response.text)
            self.assertEqual(response.headers["cache-control"], "no-store")

"""Test request context behavior.

Run these cases with python -m unittest tests.middlewares.request.test_request_context.

Class:
    RequestContextTests: Exercise request context behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from fastapi import Request
from fastapi.testclient import TestClient
from loguru import logger

from abstractions.abstraction import ILayer, configure_layer_logging
from app import Application
from services.warehouse import Warehouse
from tests.middlewares.request.abstraction import IRequestMiddlewareTest
from utilities.hmac import DeviceHMAC


class RequestContextTests(IRequestMiddlewareTest, TestCase):
    """Exercise request context behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        test_rejects_bad_references_on_all_routes_before_auth() (None): Verify that rejects bad references on all routes before auth.
        test_state_isolation_and_error_headers() (None): Verify that state isolation and error headers.
        test_worker_and_factory_logs() (None): Verify that worker and factory logs.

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
        self.proof = DeviceHMAC.from_env().issue()
        self.device = self.proof.split(".")[1]
        self.path = Path(self.enterContext(TemporaryDirectory())) / "test.db"

    def test_rejects_bad_references_on_all_routes_before_auth(self):
        """Verify that rejects bad references on all routes before auth.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        owner = Mock(path=str(self.path))
        app = Application(owner, "read", "operator")
        with TestClient(app) as c:
            for path, operations in app.openapi()["paths"].items():
                for method, operation in operations.items():
                    self.assertTrue(
                        any(p["name"] == "X-Reference-ID" and p["required"] for p in operation["parameters"])
                    )
                    self.assertEqual(c.request(method, path).status_code, 400)
            for headers in (
                {"X-Request-ID": "old"},
                {"X-Reference-URN": "old"},
                {"X-Reference-ID": ""},
                {"X-Reference-ID": "a b"},
                {"X-Reference-ID": "a" * 129},
                [("X-Reference-ID", "one"), ("x-reference-id", "two")],
            ):
                r = c.get("/health", headers=headers)
                self.assertEqual(r.status_code, 400)
                self.assertIsNone(r.json()["referenceUrn"])
                self.assertEqual(r.headers["x-reference-id"], "")
                self.assertEqual(r.headers["x-reference-urn"], "")
                self.assertEqual(r.headers["x-transaction-id"], r.headers["x-transaction-urn"])
            self.assertFalse(owner.active.called)
            for field in ("Idempotency-Key", "X-Device-Fingerprint"):
                r = c.get("/health", headers=[("x-reference-id", "id"), (field, "first"), (field, "second")])
                self.assertEqual(r.status_code, 400)

    def test_state_isolation_and_error_headers(self):
        """Verify that state isolation and error headers.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        owner = Mock(path=str(self.path))
        app = Application(owner, "read")

        def context(request: Request):
            """Return context.

            Args:
                request (Request): Incoming request and its scoped state.

            Returns:
                list: Context result.

            Raises:
                None.
            """
            return [
                request.state.reference_id,
                request.state.idempotency_key,
                request.state.device_fingerprint,
                request.state.transaction_id,
                ILayer().request_reference_id,
                ILayer().request_idempotency_key,
                ILayer().request_device_fingerprint,
            ]

        # Exercise the real registered endpoint via an override of its service.
        from dependencies.services import releases

        def inspect(request: Request):
            """Inspect test request context.

            Args:
                request (Request): Incoming request and its scoped state.

            Returns:
                Any: App state services releases returned to the caller.

            Raises:
                None.
            """
            observed[request.state.reference_id] = context(request)
            return app.state.services.releases

        observed = {}
        app.dependency_overrides[releases] = inspect

        def read(i):
            """Read test request context.

            Args:
                i (Any): I.

            Returns:
                Any: Read result.

            Raises:
                None.
            """
            headers = {"X-Reference-ID": f"ref-{i}", "X-Idempotency-Key": "ignored"}
            if i:
                headers.update({"Idempotency-Key": "retry"})
            return c.get("/health", headers=headers)

        with TestClient(app, headers={"X-Device-Fingerprint": self.proof}, raise_server_exceptions=False) as c, ThreadPoolExecutor(2) as pool:
            results = list(pool.map(read, range(2)))
            for i, r in enumerate(results):
                ref = f"ref-{i}"
                expected = [ref, "retry" if i else None, self.device]
                self.assertEqual(observed[ref], [*expected, r.headers["x-transaction-id"], *expected])
            r = c.get("/products", headers={"X-Reference-ID": "denied"})
            self.assertEqual(r.status_code, 401)
            self.assertEqual(r.headers["x-reference-id"], "denied")
            self.assertEqual(r.headers["x-reference-urn"], "denied")
            self.assertEqual(r.headers["x-transaction-id"], r.json()["transactionUrn"])

            owner.active.side_effect = RuntimeError("failure")
            r = c.get("/health", headers={"X-Reference-ID": "failed"})
            self.assertEqual(r.status_code, 500)
            self.assertEqual(r.headers["x-reference-id"], "failed")
            self.assertEqual(r.headers["x-transaction-id"], r.json()["transactionUrn"])

    def test_worker_and_factory_logs(self):
        """Verify that worker and factory logs.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        from utilities.log_identity import log_identity

        configure_layer_logging()
        events = []
        sink = logger.add(lambda msg: events.append(msg.record))
        self.addCleanup(logger.remove, sink)
        warehouse = Warehouse(self.path, 0.01)
        self.addCleanup(warehouse.close)
        with TestClient(Application(warehouse, "read", "operator")) as c:
            r = c.post(
                "/refresh",
                json={},
                headers={
                    "Authorization": "Bearer operator",
                    "X-Reference-ID": "ref-1",
                    "Idempotency-Key": "retry-1",
                    "X-Device-Fingerprint": self.proof,
                },
            )
        self.assertEqual(r.status_code, 200)
        events = [e for e in events if e["extra"].get("urn") == r.headers["x-transaction-id"]]
        self.assertTrue(
            {"factories.model", "factories.repository", "services.releases", "warehouse"}
            <= {e["extra"]["channel"] for e in events}
        )
        for e in events:
            self.assertFalse(any(k.endswith("_id") for k in e["extra"]))
            self.assertEqual(
                [e["extra"][k] for k in ("reference_urn", "idempotency_key", "device_fingerprint")],
                ["ref-1", log_identity("idempotency_key", "retry-1"), log_identity("device_fingerprint", self.device)],
            )

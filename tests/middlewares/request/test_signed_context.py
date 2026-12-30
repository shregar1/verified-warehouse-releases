"""Test signed context behavior.

Run these cases with python -m unittest tests.middlewares.request.test_signed_context.

Class:
    SignedContextTests: Exercise signed context behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import logging
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from fastapi import Request
from fastapi.testclient import TestClient

from abstractions.abstraction import ILayer
from app import Application
from dependencies.services import releases
from dtos.middleware.request_context import PostRequestContext, PreRequestContext
from tests.middlewares.request.abstraction import IRequestMiddlewareTest
from utilities.hmac import DeviceHMAC
from utilities.log_identity import log_identity
from utilities.tracing import RequestFilter


class SignedContextTests(IRequestMiddlewareTest, TestCase):
    """Exercise signed context behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        test_rejection_precedes_authentication() (None): Verify that rejection precedes authentication.
        test_authenticated_context() (None): Verify that authenticated context.
        test_agent_headers_cannot_fall_back_to_operator() (None): Verify that agent headers cannot fall back to operator.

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
        folder = Path(self.enterContext(TemporaryDirectory()))
        self.device = DeviceHMAC.from_env().issue()
        self.headers = {
            "X-Reference-ID": "integration",
            "X-Device-Fingerprint": self.device,
        }
        self.app = Application(
            Mock(path=str(folder / "warehouse")), "reader", "operator"
        )

    def test_rejection_precedes_authentication(self):
        """Verify that rejection precedes authentication.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        forged = self.device[:-1] + ("a" if self.device[-1] != "a" else "b")
        with TestClient(self.app) as client:
            for value in (
                None,
                "random",
                forged,
                log_identity("device_fingerprint", self.device),
            ):
                headers = {"X-Reference-ID": "test"}
                if value:
                    headers["X-Device-Fingerprint"] = value
                response = client.get("/private", headers=headers)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.headers["x-reference-id"], "test")
                if value:
                    self.assertNotIn(value, response.text)
            duplicate = client.get(
                "/private",
                headers=[*self.headers.items(), ("X-Device-Fingerprint", self.device)],
            )
            self.assertEqual(duplicate.status_code, 400)
            self.assertEqual(
                client.get("/private", headers=self.headers).status_code, 401
            )

    def test_authenticated_context(self):
        """Verify that authenticated context.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        captured = []

        def inspect(request: Request):
            """Inspect test signed context.

            Args:
                request (Request): Incoming request and its scoped state.

            Returns:
                Any: App state services releases returned to the caller.

            Raises:
                None.
            """
            captured.append(
                (
                    request.state.pre_context,
                    request.state.post_context,
                    ILayer().request_context,
                )
            )
            return self.app.state.services.releases

        self.app.dependency_overrides[releases] = inspect
        with TestClient(self.app, headers=self.headers) as client:
            credentials = {
                "username": "operator.test",
                "password": "temporary sample password",
            }
            created = client.post(
                "/auth/users",
                json={**credentials, "role": "operator"},
                headers={"Authorization": "Bearer operator"},
            )
            self.assertEqual(created.status_code, 201)
            token = client.post("/auth/login", json=credentials).json()["data"][
                "access_token"
            ]
            with self.assertLogs(level="INFO") as logs:
                logging.getLogger().handlers[0].addFilter(RequestFilter())
                response = client.get(
                    "/products",
                    headers={
                        "Authorization": "Bearer " + token,
                        "Idempotency-Key": "my-retry",
                        "X-Tenant-URN": "untrusted",
                        "X-User-Type-Code": "untrusted",
                    },
                )
        self.assertIsNone(ILayer().request_context)
        self.assertEqual(response.status_code, 200, response.text)
        ((pre, post, current),) = captured
        self.assertIs(type(pre), PreRequestContext)
        self.assertIs(type(post), PostRequestContext)
        self.assertEqual(post, current)
        self.assertEqual(post.request_id, response.headers["x-transaction-urn"])
        self.assertEqual(post.reference_id, "integration")
        self.assertEqual(
            post.idempotency_key, log_identity("idempotency_key", "my-retry")
        )
        self.assertEqual(
            post.device_fingerprint,
            log_identity("device_fingerprint", self.device.split(".")[1]),
        )
        self.assertNotIn(self.device, post.model_dump_json())
        self.assertTrue(post.user_urn)
        self.assertTrue(post.user_id)
        self.assertEqual(post.user_type_id, 2)
        self.assertEqual(post.user_type_code, "operator")
        self.assertEqual(post.tenant_urn, post.user_urn)
        records = [record for record in logs.records if record.urn == post.urn]
        for record in records:
            self.assertFalse(any(k.endswith("_id") for k in vars(record)))
        authorized = next(
            i
            for i, r in enumerate(records)
            if "stage=authorize outcome=ok" in r.getMessage()
        )
        self.assertGreater(authorized, 0)
        for record in records[:authorized]:
            self.assertEqual((record.user_type_code, record.tenant_urn), ("-", "-"))
        for record in records[authorized:]:
            self.assertEqual(
                (record.user_type_code, record.tenant_urn), ("operator", post.user_urn)
            )

    def test_agent_headers_cannot_fall_back_to_operator(self):
        """Verify that agent headers cannot fall back to operator.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with TestClient(self.app, headers=self.headers) as client:
            for header in ("X-Agent", "X-Agent-Key", "X-MCP-Key"):
                with self.subTest(header=header):
                    response = client.get(
                        "/products",
                        headers={
                            header: "untrusted",
                            "Authorization": "Bearer operator",
                        },
                    )
                    self.assertEqual(response.status_code, 403)

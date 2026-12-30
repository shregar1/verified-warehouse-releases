"""Test origin policy behavior.

Run these cases with python -m unittest tests.configurations.test_origin_policy.

Class:
    OriginPolicyTests: Exercise origin policy behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import Mock, patch

from fastapi import HTTPException
from starlette.datastructures import Headers

from app import Application
from configurations.security import SecurityPolicy
from controllers.api.v1 import CONTROLLERS
from decorators.access import Role, RoutePolicy
from exceptions.app import RateLimited
from middlewares.security import validate_transport
from scripts.client import ReferenceClient as TestClient
from tests.configurations.abstraction import IConfigurationTest
from utilities.budget import PrincipalBudget


class OriginPolicyTests(IConfigurationTest, unittest.TestCase):
    """Exercise origin policy behavior.

    Attributes:
        None.

    Methods:
        setUp() (None): Prepare isolated fixtures for each test.
        client(policy=None, url='http://testserver') (Any): Return client for OriginPolicyTests.
        test_headers_even_on_errors_and_forwarded_scheme_ignored() (None): Verify that headers even on errors and forwarded scheme ignored.
        test_registry_is_explicit_and_agrees_with_schema() (None): Verify that registry is explicit and agrees with schema.
        test_denied_peer_and_unsupported_agents_never_reach_controller() (None): Verify that denied peer and unsupported agents never reach controller.
        test_malformed_transport_is_rejected() (None): Verify that malformed transport is rejected.
        test_blocked_user_cannot_login_or_continue() (None): Verify that blocked user cannot login or continue.
        test_budgets_are_bounded_and_isolated() (None): Verify that budgets are bounded and isolated.
        test_invalid_configuration_and_production_docs() (None): Verify that invalid configuration and production docs.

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
        root = Path(self.enterContext(TemporaryDirectory()))
        self.owner = Mock(path=str(root / "db"))
        self.admin = {"Authorization": "Bearer operator"}

    def client(self, policy=None, url="http://testserver"):
        """Return client for OriginPolicyTests.

        Args:
            policy (Any): Policy.
            url (str): Destination or resource address.

        Returns:
            Any: Client result for OriginPolicyTests.

        Raises:
            None.
        """
        app = Application(self.owner, "reader", "operator", policy=policy)
        return self.enterContext(
            TestClient(app, base_url=url, client=("127.0.0.1", 5000), raise_server_exceptions=False)
        )

    def test_headers_even_on_errors_and_forwarded_scheme_ignored(self):
        """Verify that headers even on errors and forwarded scheme ignored.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        c = self.client()
        for r in (
            c.get("/health", headers={"X-Forwarded-Proto": "https"}),
            c.get("/release"),
            c.post("/auth/login", json={}),
        ):
            self.assertEqual(r.headers["x-frame-options"], "DENY")
            self.assertEqual(r.headers["x-content-type-options"], "nosniff")
            self.assertEqual(r.headers["referrer-policy"], "no-referrer")
            self.assertNotIn("strict-transport-security", r.headers)
        self.owner.active.side_effect = RuntimeError("private")
        r = self.client(url="https://testserver").get("/health")
        self.assertEqual(r.status_code, 500)
        self.assertIn("includeSubDomains", r.headers["strict-transport-security"])
        self.assertEqual(r.headers["x-frame-options"], "DENY")
        self.assertNotIn("private", r.text)

    def test_registry_is_explicit_and_agrees_with_schema(self):
        """Verify that registry is explicit and agrees with schema.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaises(ValueError):
            RoutePolicy([type("Undeclared", (), {})])
        with self.assertRaises(ValueError):
            RoutePolicy([CONTROLLERS[0], CONTROLLERS[0]])
        routes = RoutePolicy(CONTROLLERS)
        self.assertEqual(
            {k for k, v in routes.roles.items() if v is Role.PUBLIC},
            {("GET", "/health"), ("POST", "/auth/login")},
        )
        self.assertEqual(
            {k for k, v in routes.roles.items() if v is Role.OPERATOR},
            {("POST", "/refresh"), ("POST", "/auth/users"), ("DELETE", "/auth/users/{username}")},
        )
        for path, methods in self.client().app.openapi()["paths"].items():
            for method, op in methods.items():
                self.assertEqual("security" in op, routes.roles[method.upper(), path] is not Role.PUBLIC)

    def test_denied_peer_and_unsupported_agents_never_reach_controller(self):
        """Verify that denied peer and unsupported agents never reach controller.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with patch.dict(
            "os.environ", WAREHOUSE_ALLOWED_CIDRS="127.0.0.0/8", WAREHOUSE_DENIED_CIDRS="127.0.0.1"
        ):
            c = self.client()
            self.assertEqual(c.get("/health", headers={"X-Forwarded-For": "127.0.0.2"}).status_code, 403)
        c = self.client()
        for key in ("x-agent", "x-agent-key", "x-mcp-key"):
            self.assertEqual(
                c.post("/refresh", headers={**self.admin, key: "unknown"}, json={}).status_code, 403
            )
        self.owner.prune.assert_not_called()
        self.owner.active.assert_not_called()

    def test_malformed_transport_is_rejected(self):
        """Verify that malformed transport is rejected.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for fields in [
            [("content-length", "1"), ("transfer-encoding", "chunked")],
            [("content-length", "1"), ("content-length", "1")],
            [("transfer-encoding", "unknown")],
        ]:
            headers = Headers(raw=[(k.encode(), v.encode()) for k, v in [("host", "localhost"), *fields]])
            with self.assertRaises(HTTPException) as exc:
                validate_transport({"path": "/health"}, headers, 8192)
            self.assertEqual(exc.exception.status_code, 400)
        self.assertEqual(self.client().get("/health%0A").status_code, 400)

    def test_blocked_user_cannot_login_or_continue(self):
        """Verify that blocked user cannot login or continue.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        credentials = {"username": "restricted", "password": "temporary-only-password"}
        c = self.client()
        self.assertEqual(c.post("/auth/users", headers=self.admin, json=credentials).status_code, 201)
        token = c.post("/auth/login", json=credentials).json()["data"]["access_token"]
        blocked = self.client(SecurityPolicy(blocked_users=frozenset(["restricted"])))
        self.assertEqual(
            blocked.get("/auth/me", headers={"Authorization": "Bearer " + token}).status_code, 403
        )
        self.assertEqual(blocked.post("/auth/login", json=credentials).status_code, 401)

    def test_budgets_are_bounded_and_isolated(self):
        """Verify that budgets are bounded and isolated.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        clock = Mock(return_value=0)
        quota = PrincipalBudget(clock, limit=3, named_limit=1)
        quota.take("a", "alice")
        for key in [("b", "alice"), ("a", "bob")]:
            with self.assertRaises(RateLimited) as exc:
                quota.take(*key)
            self.assertEqual(exc.exception.retry_after, 60)
        quota.take("b", "bob")
        quota.take("b", None)
        clock.return_value = 60
        quota.take("a", "alice")
        self.assertEqual(len(quota.events), 1)

    def test_invalid_configuration_and_production_docs(self):
        """Verify that invalid configuration and production docs.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with patch.dict("os.environ", WAREHOUSE_ALLOWED_CIDRS=""):
            with self.assertRaises(ValueError):
                SecurityPolicy.from_env()
        import secrets
        self.enterContext(patch.dict("os.environ", ALPHA_DEVICE_HMAC_KEY=secrets.token_hex(32)))
        c = self.client(SecurityPolicy(production=True))
        for path in ("/docs", "/redoc", "/openapi.json"):
            self.assertEqual(c.get(path, headers=self.admin).status_code, 404)

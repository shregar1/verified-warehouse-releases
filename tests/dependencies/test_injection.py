"""Test injection behavior.

Run these cases with python -m unittest tests.dependencies.test_injection.

Class:
    InjectionTests: Exercise injection behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from app import Application
from constants.api.definition import APIS
from dependencies import DTODependency, ExceptionDependency, MiddlewareDependency, ServiceDependency
from dependencies.services import accounts, releases
from exceptions.app import ApplicationError, RateLimited
from factories import DTOFactory, OrchestratorFactory
from middlewares.access import Access
from middlewares.compression import CompressionMiddleware
from middlewares.request.context import RequestContextMiddleware
from orchestrator.api.v1.releases import HealthOrchestrator
from scripts.client import ReferenceClient
from tests.dependencies.abstraction import IDependencyTest


class InjectionTests(IDependencyTest, TestCase):
    """Exercise injection behavior.

    Attributes:
        None.

    Methods:
        application() (Application): Return application for InjectionTests.
        test_multiple_services_are_ordered_and_overridable() (None): Verify that multiple services are ordered and overridable.
        test_dto_dependency_matches_registry_and_can_be_overridden() (None): Verify that dto dependency matches registry and can be overridden.
        test_error_mapping_and_retry_header() (None): Verify that error mapping and retry header.
        test_middleware_order_and_application_isolation() (None): Verify that middleware order and application isolation.
        test_unknown_bindings_are_rejected() (None): Verify that unknown bindings are rejected.

    Example:
        None.
    """

    def application(self):
        """Return application for InjectionTests.

        Args:
            None.

        Returns:
            Application: Application result for InjectionTests.

        Raises:
            None.
        """
        root = Path(self.enterContext(TemporaryDirectory()))
        return Application(Mock(path=str(root / "warehouse")), "read", "operate")

    def test_multiple_services_are_ordered_and_overridable(self):
        """Verify that multiple services are ordered and overridable.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        seen = []

        def build(first, second):
            """Build test injection.

            Args:
                first (Any): First.
                second (Any): Second.

            Returns:
                Any: Instance returned to the caller.

            Raises:
                None.
            """
            instance = HealthOrchestrator(first)
            seen.append((first, second, instance))
            return instance

        registry = dict(OrchestratorFactory.registry, health=(build, releases, accounts))
        with patch.object(OrchestratorFactory, "registry", registry):
            app = self.application()
            override = Mock()
            app.dependency_overrides[ServiceDependency("accounts")] = lambda: override
            with ReferenceClient(app) as client:
                self.assertEqual(client.get("/health").status_code, 200)
                app.dependency_overrides.clear()
                self.assertEqual(client.get("/health").status_code, 200)
            self.assertIs(seen[0][0], app.state.services.releases)
            self.assertIs(seen[0][1], override)
            self.assertIs(seen[1][1], app.state.services.accounts)
            self.assertIsNot(seen[0][2], seen[1][2])
            with self.assertRaises(ValueError):
                OrchestratorFactory.get_instance("health", override)

    def test_dto_dependency_matches_registry_and_can_be_overridden(self):
        """Verify that dto dependency matches registry and can be overridden.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        for api in APIS:
            self.assertIs(DTODependency(api.operation_id)(), api.response_model)
        app = self.application()
        model = Mock(wraps=DTOFactory.get_class("health"))
        app.dependency_overrides[DTODependency("health")] = lambda: model
        with ReferenceClient(app) as client:
            response = client.get("/health")
        self.assertEqual(response.status_code, 200)
        model.assert_called_once()
        self.assertEqual(
            model.call_args.kwargs["transaction_urn"], response.headers["x-transaction-urn"]
        )

    def test_error_mapping_and_retry_header(self):
        """Verify that error mapping and retry header.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        app = self.application()
        service = Mock()
        service.health.side_effect = RateLimited(retry_after=13)
        app.dependency_overrides[releases] = lambda: service
        with ReferenceClient(app) as client:
            response = client.get("/health")
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "13")
        self.assertEqual(response.json()["responseKey"], "RATE_LIMITED")
        self.assertNotIn("private", ExceptionDependency.resolve(ApplicationError("private")).detail)

    def test_middleware_order_and_application_isolation(self):
        """Verify that middleware order and application isolation.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        a, b = self.application(), self.application()
        self.assertEqual([m.cls for m in a.user_middleware], [RequestContextMiddleware, Access, CompressionMiddleware])
        self.assertIsNot(releases.resolve(a.state.services), releases.resolve(b.state.services))
        for key in ("security", "accounts", "credentials"):
            self.assertIs(
                a.user_middleware[1].kwargs[key], ServiceDependency(key).resolve(a.state.services)
            )

    def test_unknown_bindings_are_rejected(self):
        """Verify that unknown bindings are rejected.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        services = self.application().state.services
        with self.assertRaises(KeyError):
            ServiceDependency("build").resolve(services)
        with self.assertRaises(KeyError):
            MiddlewareDependency("missing").resolve()
        with self.assertRaises(KeyError):
            DTODependency("missing")()

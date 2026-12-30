"""Test layer providers behavior.

Run these cases with python -m unittest tests.dependencies.test_layer_providers.

Class:
    LayerProviderTests: Exercise layer provider behavior.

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
from dependencies import DTODependency, ExceptionDependency, UtilityDependency
from dtos.middleware.request_context import PreRequestContext
from dtos.response.payloads import Health
from exceptions.app import RateLimited
from factories import MiddlewareFactory, ServiceFactory
from scripts.client import ReferenceClient
from tests.dependencies.abstraction import IDependencyTest


class LayerProviderTests(IDependencyTest, TestCase):
    """Exercise layer provider behavior.

    Attributes:
        None.

    Methods:
        application() (Application): Return application for LayerProviderTests.
        test_factory_assembles_middleware_and_resolves_each_service() (None): Verify that factory assembles middleware and resolves each service.
        test_dto_and_utility_overrides_are_per_request() (None): Verify that dto and utility overrides are per request.
        test_factories_reject_unknown_types_and_create_fresh_errors() (None): Verify that factories reject unknown types and create fresh errors.

    Example:
        None.
    """

    def application(self):
        """Return application for LayerProviderTests.

        Args:
            None.

        Returns:
            Application: Application result for LayerProviderTests.

        Raises:
            None.
        """
        root = Path(self.enterContext(TemporaryDirectory()))
        return Application(Mock(path=str(root / "warehouse")), "read", "operate")

    def test_factory_assembles_middleware_and_resolves_each_service(self):
        """Verify that factory assembles middleware and resolves each service.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with (
            patch.object(MiddlewareFactory, "build_stack", wraps=MiddlewareFactory.build_stack) as build,
            patch.object(
                ServiceFactory, "get_instance", autospec=True, side_effect=ServiceFactory.get_instance
            ) as get,
        ):
            app = self.application()
        build.assert_called_once()
        self.assertIs(build.call_args.kwargs["services"], app.state.services)
        self.assertCountEqual(
            [call.args[1] for call in get.call_args_list], ["credentials", "security", "accounts"]
        )
        self.assertTrue(all(call.args[0] is app.state.services for call in get.call_args_list))

    def test_dto_and_utility_overrides_are_per_request(self):
        """Verify that dto and utility overrides are per request.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        app = self.application()
        pre = Mock(return_value=PreRequestContext)
        health = Mock(return_value=Health)
        sanitizer = Mock(wraps=UtilityDependency("sanitize").get())
        app.dependency_overrides[DTODependency(PreRequestContext)] = pre
        app.dependency_overrides[DTODependency(Health)] = health
        app.dependency_overrides[UtilityDependency("sanitize")] = lambda: sanitizer
        with ReferenceClient(app) as client:
            for _ in range(2):
                self.assertEqual(client.get("/health").status_code, 200)
            app.dependency_overrides.clear()
            self.assertEqual(client.get("/health").status_code, 200)
        self.assertEqual(pre.call_count, 2)
        self.assertEqual(health.call_count, 2)
        self.assertEqual(sanitizer.call_count, 2)

    def test_factories_reject_unknown_types_and_create_fresh_errors(self):
        """Verify that factories reject unknown types and create fresh errors.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        with self.assertRaises(KeyError):
            DTODependency(object)()
        with self.assertRaises(KeyError):
            UtilityDependency("unknown").get()
        with self.assertRaises(TypeError):
            ExceptionDependency.create(object)
        first = ExceptionDependency.create(RateLimited, retry_after=5)
        self.assertIsNot(first, ExceptionDependency.create(RateLimited))
        self.assertEqual(ExceptionDependency.resolve(first).headers["Retry-After"], "5")

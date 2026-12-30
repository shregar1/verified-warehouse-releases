"""Test orchestration behavior.

Run these cases with python -m unittest tests.factories.test_orchestration.

Class:
    OrchestrationTests: Exercise orchestration behavior.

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
from unittest.mock import Mock

from app import Application
from controllers.api.v1 import CONTROLLERS
from dependencies.services import releases
from factories.orchestrator import OrchestratorFactory
from scripts.client import ReferenceClient as TestClient
from tests.factories.abstraction import IFactoryTest


class OrchestrationTests(IFactoryTest, TestCase):
    """Exercise orchestration behavior.

    Attributes:
        None.

    Methods:
        test_each_route_has_a_fresh_orchestrator_and_shared_service() (None): Verify that each route has a fresh orchestrator and shared service.

    Example:
        None.
    """

    def test_each_route_has_a_fresh_orchestrator_and_shared_service(self):
        """Verify that each route has a fresh orchestrator and shared service.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        root = Path(self.enterContext(TemporaryDirectory()))
        app = Application(Mock(path=str(root / "test")), "read")
        services = app.state.services
        self.assertEqual(set(OrchestratorFactory.registry), {c.name for c in CONTROLLERS})
        for controller in CONTROLLERS:
            with self.subTest(controller=controller.name):
                service = services.accounts if controller.path.startswith("/auth/") else services.releases
                first = OrchestratorFactory.get_instance(controller.name, service)
                second = OrchestratorFactory.get_instance(controller.name, service)
                self.assertIsNot(first, second)
                self.assertIs(first.service, second.service)

        # Verify FastAPI still honors overrides without changing another service.
        override = Mock()
        app.dependency_overrides[releases] = lambda: override
        with TestClient(app) as client:
            self.assertEqual(client.get("/health").status_code, 200)
            override.health.assert_called_once_with()
            del app.dependency_overrides[releases]
            self.assertEqual(client.get("/health").status_code, 200)
            services.releases.warehouse.active.assert_called_once_with()

"""Test health orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_health_orchestrator.

Class:
    HealthOrchestratorTests: Exercise health orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.response.payloads import Health
from orchestrator.api.v1.releases import HealthOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class HealthOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise health orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_checks_service_before_reporting_ok() (None): Verify that checks service before reporting ok.

    Example:
        None.
    """

    def test_checks_service_before_reporting_ok(self):
        """Verify that checks service before reporting ok.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        self.assertEqual(HealthOrchestrator(service).execute(), Health(status="ok"))
        service.health.assert_called_once_with()
        service.health.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            HealthOrchestrator(service).execute()

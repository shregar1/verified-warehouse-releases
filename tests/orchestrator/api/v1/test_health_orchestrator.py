from unittest import TestCase
from unittest.mock import Mock

from dtos.response.payloads import Health
from orchestrator.api.v1.releases import HealthOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class HealthOrchestratorTests(IV1OrchestratorTest, TestCase):
    def test_checks_service_before_reporting_ok(self):
        service = Mock()
        self.assertEqual(HealthOrchestrator(service).execute(), Health(status="ok"))
        service.health.assert_called_once_with()
        service.health.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            HealthOrchestrator(service).execute()

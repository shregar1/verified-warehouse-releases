"""Test release orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_release_orchestrator.

Class:
    ReleaseOrchestratorTests: Exercise release orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.response.payloads import Release
from orchestrator.api.v1.releases import ReleaseOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class ReleaseOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise release orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_snapshot_is_detached_from_storage() (None): Verify that snapshot is detached from storage.

    Example:
        None.
    """

    def test_snapshot_is_detached_from_storage(self):
        """Verify that snapshot is detached from storage.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        service.release.return_value.id = "r1"
        service.release.return_value.artifacts = {"monthly": "v1"}
        result = ReleaseOrchestrator(service).execute()
        service.release.return_value.artifacts.clear()
        self.assertEqual(result, Release(id="r1", artifacts={"monthly": "v1"}))

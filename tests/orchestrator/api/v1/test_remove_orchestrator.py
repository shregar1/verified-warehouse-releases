"""Test remove orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_remove_orchestrator.

Class:
    RemoveOrchestratorTests: Exercise remove orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import RemoveInput
from dtos.response.payloads import Removed
from dtos.service.accounts import DeleteAccount
from orchestrator.api.v1.accounts import RemoveOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class RemoveOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise remove orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_remove_command_and_response() (None): Verify that remove command and response.

    Example:
        None.
    """

    def test_remove_command_and_response(self):
        """Verify that remove command and response.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        command = DeleteAccount(target="alice", actor="bob")
        service.remove.return_value = "alice"
        result = RemoveOrchestrator(service).execute(
            RemoveInput(username="alice", actor_username="bob")
        )
        service.remove.assert_called_once_with(command)
        self.assertEqual(result, Removed(removed="alice"))

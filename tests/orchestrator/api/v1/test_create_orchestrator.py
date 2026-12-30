"""Test create orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_create_orchestrator.

Class:
    CreateOrchestratorTests: Exercise create orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import CreateInput
from dtos.response.payloads import User
from dtos.service.accounts import AccountProfile, Register
from orchestrator.api.v1.accounts import CreateOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class CreateOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise create orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_create_command_and_response() (None): Verify that create command and response.

    Example:
        None.
    """

    def test_create_command_and_response(self):
        """Verify that create command and response.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        command = Register(
            username="alice", role="reader", password="local demo password"
        )
        service.create.return_value = AccountProfile(username="alice", role="reader")
        result = CreateOrchestrator(service).execute(
            CreateInput(username="alice", role="reader", password="local demo password")
        )
        service.create.assert_called_once_with(command)
        self.assertEqual(result, User(username="alice", role="reader"))

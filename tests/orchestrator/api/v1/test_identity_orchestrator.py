"""Test identity orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_identity_orchestrator.

Class:
    IdentityOrchestratorTests: Exercise identity orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import ProfileInput
from dtos.response.payloads import User
from dtos.service.accounts import AccountProfile
from orchestrator.api.v1.accounts import IdentityOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class IdentityOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise identity orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_profile_command_and_response() (None): Verify that profile command and response.

    Example:
        None.
    """

    def test_profile_command_and_response(self):
        """Verify that profile command and response.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        command = AccountProfile(username="alice", role="reader")
        service.profile.return_value = command
        result = IdentityOrchestrator(service).execute(
            ProfileInput(username="alice", role="reader")
        )
        service.profile.assert_called_once_with(command)
        self.assertEqual(result, User(username="alice", role="reader"))

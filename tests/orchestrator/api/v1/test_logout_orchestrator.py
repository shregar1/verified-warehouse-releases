"""Test logout orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_logout_orchestrator.

Class:
    LogoutOrchestratorTests: Exercise logout orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import LogoutInput
from dtos.response.payloads import Logout
from dtos.service.accounts import EndSession
from orchestrator.api.v1.accounts import LogoutOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class LogoutOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise logout orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_logout_command_and_response() (None): Verify that logout command and response.

    Example:
        None.
    """

    def test_logout_command_and_response(self):
        """Verify that logout command and response.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        command = EndSession(digest=b"hash", external_expiry=13)
        service.logout.return_value = None
        result = LogoutOrchestrator(service).execute(
            LogoutInput(session=b"hash", external_expiry=13)
        )
        service.logout.assert_called_once_with(command)
        self.assertEqual(result, Logout(status="signed out"))

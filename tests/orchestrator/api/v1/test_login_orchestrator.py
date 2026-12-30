"""Test login orchestrator behavior.

Run these cases with python -m unittest tests.orchestrator.api.v1.test_login_orchestrator.

Class:
    LoginOrchestratorTests: Exercise login orchestrator behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import LoginInput
from dtos.response.payloads import Login
from dtos.service.accounts import Authenticate, IssuedToken
from orchestrator.api.v1.accounts import LoginOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class LoginOrchestratorTests(IV1OrchestratorTest, TestCase):
    """Exercise login orchestrator behavior.

    Attributes:
        None.

    Methods:
        test_login_command_and_response() (None): Verify that login command and response.

    Example:
        None.
    """

    def test_login_command_and_response(self):
        """Verify that login command and response.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        service = Mock()
        command = Authenticate(username="alice", password="local demo password")
        service.login.return_value = IssuedToken(token="opaque", lifetime=60)
        result = LoginOrchestrator(service).execute(
            LoginInput(username="alice", password="local demo password")
        )
        service.login.assert_called_once_with(command)
        self.assertEqual(
            result, Login(access_token="opaque", expires_in=60, token_type="bearer")
        )

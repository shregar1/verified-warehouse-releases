from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import LoginInput
from dtos.response.payloads import Login
from dtos.service.accounts import Authenticate, IssuedToken
from orchestrator.api.v1.accounts import LoginOrchestrator


class LoginOrchestratorTests(TestCase):
    def test_login_command_and_response(self):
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

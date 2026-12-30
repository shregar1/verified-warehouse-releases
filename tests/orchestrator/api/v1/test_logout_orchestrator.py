from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import LogoutInput
from dtos.response.payloads import Logout
from dtos.service.accounts import EndSession
from orchestrator.api.v1.accounts import LogoutOrchestrator


class LogoutOrchestratorTests(TestCase):
    def test_logout_command_and_response(self):
        service = Mock()
        command = EndSession(digest=b"hash", external_expiry=13)
        service.logout.return_value = None
        result = LogoutOrchestrator(service).execute(
            LogoutInput(session=b"hash", external_expiry=13)
        )
        service.logout.assert_called_once_with(command)
        self.assertEqual(result, Logout(status="signed out"))

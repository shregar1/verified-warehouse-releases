from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import ProfileInput
from dtos.response.payloads import User
from dtos.service.accounts import AccountProfile
from orchestrator.api.v1.accounts import IdentityOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class IdentityOrchestratorTests(IV1OrchestratorTest, TestCase):
    def test_profile_command_and_response(self):
        service = Mock()
        command = AccountProfile(username="alice", role="reader")
        service.profile.return_value = command
        result = IdentityOrchestrator(service).execute(
            ProfileInput(username="alice", role="reader")
        )
        service.profile.assert_called_once_with(command)
        self.assertEqual(result, User(username="alice", role="reader"))

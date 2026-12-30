from unittest import TestCase
from unittest.mock import Mock

from dtos.orchestrator.accounts import CreateInput
from dtos.response.payloads import User
from dtos.service.accounts import AccountProfile, Register
from orchestrator.api.v1.accounts import CreateOrchestrator
from tests.orchestrator.api.v1.abstraction import IV1OrchestratorTest


class CreateOrchestratorTests(IV1OrchestratorTest, TestCase):
    def test_create_command_and_response(self):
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

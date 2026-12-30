from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.accounts import RemoveController
from dtos.orchestrator.accounts import RemoveInput
from models.identity import Identity
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class RemoveControllerTests(IV1ControllerTest, TestCase):
    def test_forwards_only_required_identity_fields(self):
        flow, request = Mock(), Mock()
        request.state.identity = Identity(
            "alice", "operator", b"digest", 123, user_id=4
        )
        RemoveController(flow).handle("bob", request)
        flow.execute.assert_called_once_with(
            RemoveInput(username="bob", actor_username="alice")
        )

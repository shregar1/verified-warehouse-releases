from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.accounts import IdentityController
from dtos.orchestrator.accounts import ProfileInput
from models.identity import Identity
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class IdentityControllerTests(IV1ControllerTest, TestCase):
    def test_forwards_only_required_identity_fields(self):
        flow, request = Mock(), Mock()
        request.state.identity = Identity(
            "alice", "operator", b"digest", 123, user_id=4
        )
        IdentityController(flow).handle(request)
        flow.execute.assert_called_once_with(
            ProfileInput(username="alice", role="operator")
        )

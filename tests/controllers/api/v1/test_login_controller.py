from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.accounts import LoginController
from dtos.orchestrator.accounts import LoginInput
from dtos.request.accounts import Credentials
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class LoginControllerTests(IV1ControllerTest, TestCase):
    def test_projects_credentials_into_internal_input(self):
        flow = Mock()
        body = Credentials(username="alice", password="sample secret value")
        LoginController(flow).handle(body)
        (value,) = flow.execute.call_args.args
        self.assertIs(type(value), LoginInput)
        self.assertEqual(value.username, body.username)
        self.assertEqual(value.password, body.password)
        self.assertNotIn("sample secret value", repr(value))

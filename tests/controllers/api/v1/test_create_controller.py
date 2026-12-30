"""Test create controller behavior.

Run these cases with python -m unittest tests.controllers.api.v1.test_create_controller.

Class:
    CreateControllerTests: Exercise create controller behavior.

Method:
    None.

Var:
    None.

Example:
    None.
"""

from unittest import TestCase
from unittest.mock import Mock

from controllers.api.v1.accounts import CreateController
from dtos.orchestrator.accounts import CreateInput
from dtos.request.accounts import NewUser
from tests.controllers.api.v1.abstraction import IV1ControllerTest


class CreateControllerTests(IV1ControllerTest, TestCase):
    """Exercise create controller behavior.

    Attributes:
        None.

    Methods:
        test_projects_credentials_into_internal_input() (None): Verify that projects credentials into internal input.

    Example:
        None.
    """

    def test_projects_credentials_into_internal_input(self):
        """Verify that projects credentials into internal input.

        Args:
            None.

        Returns:
            None.

        Raises:
            None.
        """
        flow = Mock()
        body = NewUser(username="alice", password="sample secret value")
        CreateController(flow).handle(body)
        (value,) = flow.execute.call_args.args
        self.assertIs(type(value), CreateInput)
        self.assertEqual(value.username, body.username)
        self.assertEqual(value.password, body.password)
        self.assertNotIn("sample secret value", repr(value))
